from Dingraia.lazy import *
import sys
import os
from datetime import datetime
from loguru import logger

# 添加父目录到路径以导入数据库客户端
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))
from database.mysql_client import mysql_client


class FundingRateMonitor:
    """资费监控类"""
    
    def __init__(self):
        self.mysql_client = mysql_client
    
    async def get_latest_funding_rates(self, direction="positive", limit=3):
        """
        获取最新的资费数据
        
        Args:
            direction: "positive" 正向资费(降序), "negative" 负向资费(升序)
            limit: 返回条数，默认3条
        
        Returns:
            list: 资费数据列表
        """
        if not self.mysql_client.pool:
            success = await self.mysql_client.connect()
            if not success:
                return []
        
        async with self.mysql_client.pool.acquire() as conn:
            async with conn.cursor() as cursor:
                # 步骤1: 获取最新时间并向下取整到5分钟间隔
                latest_time_sql = """
                SELECT MAX(updated_at) as max_time
                FROM funding_rates
                """
                await cursor.execute(latest_time_sql)
                max_time_result = await cursor.fetchone()
                
                if not max_time_result or not max_time_result[0]:
                    logger.warning("funding_rates表中没有找到数据")
                    return []
                
                max_time = max_time_result[0]
                
                # 使用SQL向下取整到5分钟间隔
                rounded_time_sql = """
                SELECT DATE_FORMAT(
                    DATE_SUB(%s, INTERVAL MINUTE(%s) %% 5 MINUTE),
                    '%%Y-%%m-%%d %%H:%%i:00'
                ) as rounded_time
                """
                await cursor.execute(rounded_time_sql, (max_time, max_time))
                rounded_time_result = await cursor.fetchone()
                rounded_time = rounded_time_result[0]
                
                logger.info(f"最新时间: {max_time}, 取整后: {rounded_time}")
                
                # 设置时间窗口：前后各2.5分钟（总5分钟窗口）
                time_start_sql = """
                SELECT DATE_SUB(%s, INTERVAL 150 SECOND) as time_start
                """
                time_end_sql = """  
                SELECT DATE_ADD(%s, INTERVAL 150 SECOND) as time_end
                """
                
                await cursor.execute(time_start_sql, (rounded_time,))
                time_start = (await cursor.fetchone())[0]
                
                await cursor.execute(time_end_sql, (rounded_time,))
                time_end = (await cursor.fetchone())[0]
                
                logger.info(f"时间窗口: [{time_start}, {time_end}] (前后各2.5分钟)")
                
                # 步骤2: 根据方向设置排序和过滤条件
                if direction == "positive":
                    # 正向资费：取最大的正值
                    order_by = "last_funding_rate DESC"
                    rate_filter = "AND last_funding_rate > 0"
                else:
                    # 负向资费：取最小的负值（最负的）
                    order_by = "last_funding_rate ASC"
                    rate_filter = "AND last_funding_rate < 0"
                
                # 步骤3: 查询时间窗口内的资费数据，每个symbol+exchange组合只取最新一条
                sql = f"""
                SELECT 
                    exchange, symbol, last_funding_rate, updated_at
                FROM (
                    SELECT 
                        exchange, symbol, last_funding_rate, updated_at,
                        ROW_NUMBER() OVER (PARTITION BY CONCAT(symbol, '-', exchange) ORDER BY updated_at DESC) as rn
                    FROM funding_rates 
                    WHERE updated_at >= %s
                      AND updated_at <= %s
                      AND last_funding_rate IS NOT NULL
                      {rate_filter}
                ) ranked
                WHERE rn = 1
                ORDER BY {order_by}
                LIMIT %s
                """
                
                await cursor.execute(sql, (time_start, time_end, limit))
                results = await cursor.fetchall()
                
                funding_rates = []
                for row in results:
                    exchange, symbol, last_funding_rate, updated_at = row
                    funding_rates.append({
                        'exchange': exchange,
                        'symbol': symbol,
                        'last_funding_rate': float(last_funding_rate) if last_funding_rate else 0,
                        'updated_at': updated_at.strftime('%Y-%m-%d %H:%M:%S')
                    })
                
                logger.info(f"找到 {len(funding_rates)} 个{'正向' if direction == 'positive' else '负向'}资费数据")
                
                # 调试输出
                for i, rate in enumerate(funding_rates, 1):
                    logger.debug(f"{i}. {rate['symbol']} {rate['last_funding_rate']:.6f} {rate['exchange']}")
                
                return funding_rates
    
    def format_funding_rate(self, rate):
        """格式化资费为百分比显示"""
        return f"{rate * 100:.6f}%"
    
    def format_funding_message(self, funding_rates, direction):
        """格式化资费消息"""
        if not funding_rates:
            return f"暂无{'正向' if direction == 'positive' else '负向'}资费数据"
        
        direction_text = "正向" if direction == "positive" else "负向"
        message = f"{direction_text}资费前{len(funding_rates)}名:\n\n"
        
        for i, rate in enumerate(funding_rates, 1):
            formatted_rate = self.format_funding_rate(rate['last_funding_rate'])
            message += f"{i}. 交易对：{rate['symbol']} 资费：{formatted_rate} 交易所：{rate['exchange']}\n"
        
        return message.strip()


# 创建全局实例
funding_monitor = FundingRateMonitor()


@channel.use(ListenerSchema(listening_events=[GroupMessage]))
async def funding_rate_handler(app: Dingtalk, group: Group, message: MessageChain):
    """处理资费查询消息"""
    message_text = str(message).strip()
    
    try:
        if message_text == "正向资费":
            logger.info("收到正向资费查询请求")
            funding_rates = await funding_monitor.get_latest_funding_rates(direction="positive")
            response = funding_monitor.format_funding_message(funding_rates, "positive")
            await app.send_message(group, response)
            
        elif message_text == "负向资费":
            logger.info("收到负向资费查询请求")
            funding_rates = await funding_monitor.get_latest_funding_rates(direction="negative")
            response = funding_monitor.format_funding_message(funding_rates, "negative")
            await app.send_message(group, response)
            
    except Exception as e:
        logger.error(f"处理资费查询失败: {e}")
        await app.send_message(group, f"查询资费失败: {str(e)}")