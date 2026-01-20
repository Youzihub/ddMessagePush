import aiomysql
import asyncio
import json
import math
import sys
import os
from datetime import datetime, timedelta
from loguru import logger

# 添加父目录到路径以导入配置加载器
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))
from config_loader import config


class MySQLClient:
    def __init__(self):
        self.pool = None
        # 从YAML配置文件加载数据库配置
        db_config = config.get_database_config()
        self.config = {
            'host': db_config.get('host', 'localhost'),
            'user': db_config.get('user', 'root'),
            'password': db_config.get('password', ''),
            'db': db_config.get('db', 'test'),
            'port': db_config.get('port', 3306),
            'charset': db_config.get('charset', 'utf8mb4'),
            'autocommit': db_config.get('autocommit', True)
        }
        
        # 连接池配置
        self.pool_config = {
            'minsize': db_config.get('minsize', 1),
            'maxsize': db_config.get('maxsize', 10)
        }
    
    async def connect(self):
        """建立数据库连接池"""
        try:
            self.pool = await aiomysql.create_pool(
                **self.config,
                **self.pool_config
            )
            logger.info("MySQL连接池创建成功")
            return True
        except Exception as e:
            logger.error(f"MySQL连接失败: {e}")
            return False
    
    async def close(self):
        """关闭连接池"""
        if self.pool:
            self.pool.close()
            await self.pool.wait_closed()
            logger.info("MySQL连接池已关闭")
    
    async def reconnect(self):
        """重新连接数据库"""
        logger.info("尝试重新连接MySQL...")
        try:
            # 关闭现有连接
            if self.pool:
                self.pool.close()
                await self.pool.wait_closed()
                self.pool = None
            
            # 建立新连接
            success = await self.connect()
            if success:
                logger.info("MySQL重连成功")
                return True
            else:
                logger.error("MySQL重连失败")
                return False
        except Exception as e:
            logger.error(f"MySQL重连异常: {e}")
            return False
    
    async def get_high_apr_opportunities(self):
        """获取最新时间的APR套利机会前5个"""
        max_retries = 3
        for attempt in range(max_retries):
            try:
                if not self.pool:
                    success = await self.connect()
                    if not success:
                        if attempt < max_retries - 1:
                            logger.warning(f"连接失败，第{attempt + 1}次重试...")
                            await asyncio.sleep(5)
                            continue
                        return []
                
                async with self.pool.acquire() as conn:
                    async with conn.cursor() as cursor:
                        # 获取最新数据时间，向下取整到5分钟间隔
                        latest_time_sql = """
                        SELECT 
                            DATE_FORMAT(
                                DATE_SUB(MAX(updated_at), INTERVAL MINUTE(MAX(updated_at)) % 5 MINUTE),
                                '%Y-%m-%d %H:%i:00'
                            ) as latest_time
                        FROM arbitrage_opportunities
                        """
                        await cursor.execute(latest_time_sql)
                        latest_time_result = await cursor.fetchone()
                        
                        if not latest_time_result[0]:
                            logger.warning("没有找到数据")
                            return []
                        
                        latest_time = latest_time_result[0]
                        logger.info(f"最新数据时间(5分钟取整): {latest_time}")
                        
                        # 获取最近5分钟时间范围内的所有数据，过滤负向策略类型，按APR数值排序取前5个
                        sql = """
                        SELECT 
                            strategy_type, exchanges, symbols, expected_profit, 
                            profit_rate, risk_level, details, updated_at
                        FROM arbitrage_opportunities 
                        WHERE updated_at >= %s 
                          AND updated_at < DATE_ADD(%s, INTERVAL 5 MINUTE)
                          AND strategy_type IS NOT NULL
                          AND strategy_type NOT LIKE %s
                          AND JSON_EXTRACT(details, '$.apr') IS NOT NULL
                        ORDER BY CAST(JSON_EXTRACT(details, '$.apr') AS DECIMAL(10,6)) DESC
                        LIMIT 5
                        """
                        
                        logger.info(f"查询时间范围 {latest_time} ~ {latest_time}+5分钟 内数据，过滤负向策略，按APR排序取前5个")
                        await cursor.execute(sql, (latest_time, latest_time, '%合约负向%'))
                        results = await cursor.fetchall()
                        
                        opportunities = []
                        
                        for row in results:
                            (strategy_type, exchanges, symbols, expected_profit, profit_rate, risk_level, details, updated_at) = row
                            try:
                                # 解析details JSON数据
                                if isinstance(details, str):
                                    detail_data = json.loads(details)
                                else:
                                    detail_data = details
                                
                                # 解析symbols数组
                                if isinstance(symbols, str):
                                    symbol_list = json.loads(symbols)
                                else:
                                    symbol_list = symbols if symbols else []
                                
                                # 处理exchanges字段，确保JSON格式数据用逗号分隔显示
                                if isinstance(exchanges, str):
                                    try:
                                        # 尝试解析为JSON数组
                                        exchange_data = json.loads(exchanges)
                                        if isinstance(exchange_data, list):
                                            exchange_pair = exchange_data
                                            # JSON数组用逗号分隔显示
                                            exchange_display = ', '.join(str(ex) for ex in exchange_data)
                                        else:
                                            exchange_pair = [exchange_data]
                                            exchange_display = str(exchange_data)
                                    except json.JSONDecodeError:
                                        # 如果不是JSON，按"-"分割
                                        if '-' in exchanges:
                                            exchange_pair = exchanges.split('-')
                                            exchange_display = ', '.join(exchange_pair)
                                        else:
                                            exchange_pair = [exchanges]
                                            exchange_display = exchanges
                                elif isinstance(exchanges, list):
                                    exchange_pair = exchanges
                                    exchange_display = ', '.join(str(ex) for ex in exchanges)
                                else:
                                    exchange_pair = ['Unknown']
                                    exchange_display = 'Unknown'
                                
                                # 从details JSON中获取APR值并 * 100
                                raw_apr = detail_data.get('apr', 0)
                                apr_percent = raw_apr * 100  # APR * 100 转为百分比显示
                                
                                logger.debug(f"APR原值: {raw_apr} -> 显示: {apr_percent:.2f}%")
                                
                                # 构建opportunity对象，使用实际数据库字段
                                opportunity = {
                                    'strategy_type': strategy_type or 'Unknown',
                                    'symbol': symbol_list[0] if symbol_list else 'Unknown',
                                    'exchanges': exchange_pair,  # 交易所列表
                                    'exchange_display': exchange_display,  # JSON格式用逗号分隔显示
                                    'expected_profit': expected_profit,
                                    'profit_rate': profit_rate,
                                    'risk_level': risk_level,
                                    'apr': apr_percent,
                                    'updated_at': updated_at.strftime('%Y-%m-%d %H:%M:%S')
                                }
                                opportunities.append(opportunity)
                            
                            except (json.JSONDecodeError, KeyError, TypeError) as e:
                                logger.warning(f"解析数据失败: {e}")
                                continue
                        
                        logger.info(f"找到 {len(opportunities)} 个套利机会")
                        
                        # 调试：输出所有机会的APR值
                        for i, opp in enumerate(opportunities):
                            logger.debug(f"机会{i+1} - {opp['symbol']}: APR={opp['apr']:.2f}%")
                        
                        return opportunities
            
            except Exception as e:
                logger.error(f"查询数据库失败 (第{attempt + 1}次尝试): {e}")
                
                # 如果是MySQL连接错误，尝试重连
                if "Lost connection" in str(e) or "MySQL server has gone away" in str(e):
                    logger.warning("检测到MySQL连接问题，尝试重连...")
                    self.pool = None  # 清空现有连接
                    if attempt < max_retries - 1:
                        await asyncio.sleep(5 * (attempt + 1))  # 递增等待时间
                        continue
                
                if attempt < max_retries - 1:
                    await asyncio.sleep(2 * (attempt + 1))
                else:
                    logger.error("数据库查询最终失败")
                    return []
    
    async def format_opportunities_message(self, opportunities):
        """格式化套利机会消息"""
        if not opportunities:
            return "暂无高APR套利机会"
        
        message = "高APR套利机会提醒\n\n"
        
        # 直接使用数据库返回的真实数据，不做额外处理
        # SQL已经排序并限制前5个，交易对不会重复
        for opp in opportunities:
            message += f"交易对 {opp['symbol']} 年化 {opp['apr']:.2f}% "
            message += f"交易所：{opp['exchange_display']}\n\n"
        
        message += f"总计: {len(opportunities)} 个机会"
        return message

    async def get_funding_rate_alerts(self, threshold=1.2):
        """获取超过阈值的资费提醒 - 用于自动监控
        threshold: 阈值百分比 (如1.2表示1.2%), 内部会转换为数据库存储格式
        """
        max_retries = 3
        for attempt in range(max_retries):
            try:
                if not self.pool:
                    success = await self.connect()
                    if not success:
                        if attempt < max_retries - 1:
                            logger.warning(f"连接失败，第{attempt + 1}次重试...")
                            await asyncio.sleep(5)
                            continue
                        return []
                
                async with self.pool.acquire() as conn:
                    async with conn.cursor() as cursor:
                        # 获取最新数据时间
                        latest_time_sql = """
                        SELECT MAX(updated_at) as latest_time
                        FROM funding_rates
                        """
                        await cursor.execute(latest_time_sql)
                        latest_time_result = await cursor.fetchone()
                        
                        if not latest_time_result[0]:
                            logger.warning("funding_rates表中没有找到数据")
                            return []
                        
                        latest_time = latest_time_result[0]
                        logger.info(f"funding_rates最新数据时间: {latest_time}")
                        
                        # 获取正向和负向超过阈值的资费 - 使用动态阈值
                        sql = """
                        SELECT 
                            symbol, exchange, last_funding_rate, updated_at
                        FROM funding_rates 
                        WHERE updated_at >= DATE_SUB(%s, INTERVAL 5 MINUTE)
                          AND (last_funding_rate > %s OR last_funding_rate < %s)
                          AND ABS(last_funding_rate) > %s
                        ORDER BY ABS(last_funding_rate) DESC
                        """
                        
                        # 将百分比阈值转换为数据库存储格式 (1.2% -> 0.012)
                        db_threshold = threshold / 100
                        negative_threshold = -db_threshold
                        logger.info(f"查询资费阈值: 正向>{threshold}% (数据库值>{db_threshold}), 负向<-{threshold}% (数据库值<{negative_threshold})")
                        await cursor.execute(sql, (latest_time, db_threshold, negative_threshold, db_threshold))
                        results = await cursor.fetchall()
                        
                        funding_alerts = []
                        
                        for row in results:
                            (symbol, exchange, last_funding_rate, updated_at) = row
                            try:
                                # 构建资费提醒对象，将数据库的小数值转换为百分比显示
                                funding_rate_percent = last_funding_rate * 100  # 转换为百分比显示
                                alert = {
                                    'symbol': symbol or 'Unknown',
                                    'exchange': exchange or 'Unknown', 
                                    'funding_rate': last_funding_rate,  # 原始数据库值
                                    'funding_rate_percent': funding_rate_percent,  # 百分比显示值
                                    'is_positive': last_funding_rate > 0,
                                    'updated_at': updated_at.strftime('%Y-%m-%d %H:%M:%S')
                                }
                                funding_alerts.append(alert)
                            
                            except (KeyError, TypeError) as e:
                                logger.warning(f"解析资费数据失败: {e}")
                                continue
                        
                        logger.info(f"找到 {len(funding_alerts)} 个超过阈值的资费")
                        
                        # 调试：输出所有资费提醒的值
                        for i, alert in enumerate(funding_alerts):
                            logger.debug(f"资费{i+1} - {alert['symbol']}: {alert['funding_rate_percent']:.4f}%")
                        
                        return funding_alerts
            
            except Exception as e:
                logger.error(f"查询funding_rates表失败 (第{attempt + 1}次尝试): {e}")
                
                # 如果是MySQL连接错误，尝试重连
                if "Lost connection" in str(e) or "MySQL server has gone away" in str(e):
                    logger.warning("检测到MySQL连接问题，尝试重连...")
                    self.pool = None  # 清空现有连接
                    if attempt < max_retries - 1:
                        await asyncio.sleep(5 * (attempt + 1))  # 递增等待时间
                        continue
                
                if attempt < max_retries - 1:
                    await asyncio.sleep(2 * (attempt + 1))
                else:
                    logger.error("资费查询最终失败")
                    return []

    async def format_funding_rate_message(self, funding_alerts, threshold=1.2):
        """格式化资费监控消息 - 改进版本，列表结构更清晰"""
        if not funding_alerts:
            return None  # 没有数据时返回None，不发送消息
        
        # 分离正向和负向资费，使用动态阈值过滤
        positive_rates = [alert for alert in funding_alerts 
                         if alert['is_positive'] and alert['funding_rate_percent'] > threshold]
        negative_rates = [alert for alert in funding_alerts 
                         if not alert['is_positive'] and alert['funding_rate_percent'] < -threshold]
        
        # 如果过滤后没有符合阈值的数据，不发送消息
        if not positive_rates and not negative_rates:
            return None
        
        message = "🚨 **资费监控提醒**\n\n"
        
        if positive_rates:
            message += f"📈 **正向高资费 (>{threshold}%)**\n"
            for i, alert in enumerate(positive_rates, 1):
                message += f"   {i}. **{alert['symbol']}**\n"
                message += f"      • 资费: **{alert['funding_rate_percent']:.4f}%**\n"
                message += f"      • 交易所: {alert['exchange']}\n"
                message += f"      • 更新时间: {alert['updated_at']}\n\n"
        
        if negative_rates:
            message += f"📉 **负向高资费 (<-{threshold}%)**\n"
            for i, alert in enumerate(negative_rates, 1):
                message += f"   {i}. **{alert['symbol']}**\n"
                message += f"      • 资费: **{alert['funding_rate_percent']:.4f}%**\n"
                message += f"      • 交易所: {alert['exchange']}\n"
                message += f"      • 更新时间: {alert['updated_at']}\n\n"
        
        total_count = len(positive_rates) + len(negative_rates)
        message += f"💡 **总计**: {total_count} 个高资费机会\n"
        message += f"⚠️ **提醒**: 仅显示绝对值>{threshold}%的资费"
        
        return message


    async def debug_apr_values(self):
        """调试方法：查看数据库中原APR值和时间分布"""
        if not self.pool:
            success = await self.connect()
            if not success:
                return
        
        async with self.pool.acquire() as conn:
            async with conn.cursor() as cursor:
                # 查看最近几个时间点的数据
                logger.info("=== 查看最近几个时间点的数据 ===")
                time_sql = """
                SELECT DISTINCT updated_at 
                FROM arbitrage_opportunities 
                ORDER BY updated_at DESC 
                LIMIT 5
                """
                await cursor.execute(time_sql)
                time_results = await cursor.fetchall()
                
                logger.info("最近5个更新时间:")
                for row in time_results:
                    logger.info(f"  {row[0]}")
                
                # 查看每个时间点的最高APR
                logger.info("=== 每个时间点的最高APR ===")
                for time_row in time_results:
                    update_time = time_row[0]
                    apt_sql = """
                    SELECT 
                        symbols, JSON_EXTRACT(details, '$.apr') as raw_apr
                    FROM arbitrage_opportunities 
                    WHERE updated_at = %s
                    ORDER BY JSON_EXTRACT(details, '$.apr') DESC
                    LIMIT 1
                    """
                    await cursor.execute(apt_sql, (update_time,))
                    apr_results = await cursor.fetchall()
                    
                    if apr_results:
                        symbols, max_apr = apr_results[0]
                        logger.info(f"时间 {update_time}: 最高APR = {max_apr} ({symbols})")
                
                # 查看当前最新时间的所有数据
                logger.info("=== 最新时间的所有APR数据 ===")
                latest_sql = """
                SELECT 
                    symbols, JSON_EXTRACT(details, '$.apr') as raw_apr, exchanges
                FROM arbitrage_opportunities 
                WHERE updated_at = (SELECT MAX(updated_at) FROM arbitrage_opportunities)
                ORDER BY JSON_EXTRACT(details, '$.apr') DESC
                """
                
                await cursor.execute(latest_sql)
                results = await cursor.fetchall()
                
                logger.info(f"最新时间共有 {len(results)} 条记录:")
                for i, row in enumerate(results[:10], 1):  # 只显示前10条
                    symbols, raw_apr, exchanges = row
                    logger.info(f"  {i}. Symbol: {symbols}, APR: {raw_apr}, 交易所: {exchanges}")


# 全局MySQL客户端实例
mysql_client = MySQLClient()