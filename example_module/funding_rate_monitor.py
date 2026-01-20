import sys
import os
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from Dingraia.lazy import *
from Dingraia.message.chain import MessageChain
from Dingraia.message.element import Markdown
from database.mysql_client import mysql_client
from config_loader import config
import asyncio
import aiohttp
import json
from loguru import logger


class FundingRateMonitor:
    def __init__(self, app: Dingtalk):
        self.app = app
        self.is_running = False
        self.task = None
        self.current_group = None
        self.pending_message = None
        
        # 从配置文件加载设置，如果没有则使用默认值
        try:
            self.funding_rate_config = config.get_funding_rate_config()
        except:
            logger.warning("配置文件中未找到funding_rate配置，使用默认值")
            self.funding_rate_config = {}
            
        self.check_interval = self.funding_rate_config.get('checkInterval', 300)  # 默认5分钟
        self.threshold = self.funding_rate_config.get('threshold', 1.2)  # 默认1.2%阈值，只监控高资费
        self.max_results = self.funding_rate_config.get('maxResults', 10)  # 最大结果数
        
        logger.info(f"资费监控配置: 检查间隔={self.check_interval}秒, 阈值={self.threshold}%, 最大结果={self.max_results}")
    
    async def start_monitoring(self):
        """开始监控资费"""
        if self.is_running:
            return
        
        self.is_running = True
        logger.info(f"开始资费监控，每{self.check_interval}秒检查一次，阈值>{self.threshold}%")
        
        # 启动定时任务
        self.task = asyncio.create_task(self._monitoring_loop())
    
    async def stop_monitoring(self):
        """停止监控"""
        self.is_running = False
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass
        logger.info("资费监控已停止")
    
    async def _monitoring_loop(self):
        """监控循环"""
        while self.is_running:
            try:
                # 获取超过阈值的资费提醒
                funding_alerts = await mysql_client.get_funding_rate_alerts(self.threshold)
                
                if funding_alerts:
                    # 限制结果数量
                    if len(funding_alerts) > self.max_results:
                        funding_alerts = funding_alerts[:self.max_results]
                        logger.info(f"资费结果数量限制为 {self.max_results} 个")
                    
                    # 格式化消息，传递当前监控器的阈值
                    message = await mysql_client.format_funding_rate_message(funding_alerts, self.threshold)
                    
                    if message:  # 只有在有消息时才发送
                        # 推送到当前群组
                        await self._broadcast_message(message)
                    else:
                        logger.debug("没有符合条件的资费数据，跳过发送")
                else:
                    logger.debug("暂无超过阈值的资费")
                
                # 等待配置的时间间隔
                await asyncio.sleep(self.check_interval)
                
            except Exception as e:
                logger.error(f"资费监控循环出错: {e}")
                # MySQL连接错误，尝试重连
                if "Lost connection to MySQL server" in str(e) or "MySQL server has gone away" in str(e):
                    logger.warning("MySQL连接丢失，尝试重新连接...")
                    try:
                        await mysql_client.reconnect()
                        logger.info("MySQL重连成功")
                        await asyncio.sleep(10)  # 重连后等待10秒
                    except Exception as reconnect_error:
                        logger.error(f"MySQL重连失败: {reconnect_error}")
                        await asyncio.sleep(60)  # 重连失败等待1分钟
                else:
                    await asyncio.sleep(60)  # 其他错误等待1分钟再重试
    
    async def _send_webhook_fallback(self, message: str):
        """直接使用webhook发送消息作为降级方案"""
        webhook_url = "https://oapi.dingtalk.com/robot/send?access_token=b055906a34803d1522e69a5d220369820d4fe0083a9b2b96c18d5c6fd25ae820"
        
        # 构建markdown消息载荷
        payload = {
            "msgtype": "markdown",
            "markdown": {
                "title": "资费监控提醒",
                "text": message
            }
        }
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(webhook_url, json=payload, headers={'Content-Type': 'application/json'}) as response:
                    if response.status == 200:
                        result = await response.json()
                        if result.get('errcode') == 0:
                            logger.info("Webhook降级消息发送成功")
                        else:
                            logger.error(f"Webhook发送失败: {result}")
                    else:
                        logger.error(f"Webhook HTTP错误: {response.status}")
        except Exception as e:
            logger.error(f"Webhook降级发送失败: {e}")
            
            # 最后的文本降级方案
            try:
                if self.current_group and hasattr(self.current_group, 'id'):
                    text_payload = {
                        "msgtype": "text",
                        "text": {
                            "content": f"⚠️ 消息发送失败，以文本形式发送:\n{message[:1000]}..."
                        }
                    }
                    async with aiohttp.ClientSession() as session:
                        async with session.post(webhook_url, json=text_payload, headers={'Content-Type': 'application/json'}) as response:
                            if response.status == 200:
                                logger.info("文本降级消息发送成功")
            except Exception as text_error:
                logger.error(f"文本降级消息也发送失败: {text_error}")
    
    async def _broadcast_message(self, message: str):
        """广播消息到当前群组"""
        max_retries = 3
        retry_delay = 2  # 秒
        
        for attempt in range(1, max_retries + 1):
            try:
                if self.current_group:
                    # 发送Markdown消息到当前群组
                    markdown_msg = Markdown(
                        title="资费监控提醒",
                        text=message
                    )
                    
                    await self.app.send_message(self.current_group, markdown_msg)
                    logger.info(f"成功推送资费消息到群组 (尝试 {attempt}/{max_retries})")
                    logger.debug(f"消息内容: {message[:200]}...")
                    return  # 成功发送，退出函数
                else:
                    logger.warning("没有可用的群组发送消息")
                    return
                    
            except Exception as e:
                logger.error(f"广播消息失败 (尝试 {attempt}/{max_retries}): {e}")
                if attempt < max_retries:
                    await asyncio.sleep(retry_delay)
                else:
                    # 最终失败后，记录完整的消息内容
                    logger.error(f"消息发送最终失败: {message[:500]}...")
                    
                    # 尝试直接webhook发送作为降级方案
                    await self._send_webhook_fallback(message)


# 全局监控实例
funding_rate_monitor = None


@channel.use(ListenerSchema(listening_events=[GroupMessage]))
async def handle_group_message(app: Dingtalk, group: Group, message: MessageChain):
    """处理群组消息，通过命令启动/停止资费监控"""
    global funding_rate_monitor
    
    message_text = str(message).strip()
    
    if message_text == "开始资费监控":
        # 初始化监控器
        if funding_rate_monitor is None:
            funding_rate_monitor = FundingRateMonitor(app)
        
        # 设置当前群组
        funding_rate_monitor.current_group = group
        
        # 如果已经在运行，先停止
        if funding_rate_monitor.is_running:
            await funding_rate_monitor.stop_monitoring()
            await asyncio.sleep(1)
        
        # 开始监控
        await funding_rate_monitor.start_monitoring()
        
        # 发送启动消息
        interval_minutes = funding_rate_monitor.check_interval // 60
        interval_display = f"{interval_minutes}分钟" if interval_minutes > 0 else f"{funding_rate_monitor.check_interval}秒"
        
        startup_msg = Markdown(
            text=f"🚨 **资费监控已启动**\n\n"
                 f"- 监控间隔: {interval_display}\n"
                 f"- 资费阈值: ±{funding_rate_monitor.threshold}%\n"
                 f"- 最大结果: {funding_rate_monitor.max_results}个\n"
                 f"- 数据来源: funding_rates表\n"
                 f"- 监控条件: 正向>{funding_rate_monitor.threshold}% 或 负向<-{funding_rate_monitor.threshold}%\n\n"
                 f"系统将自动推送超过阈值的资费提醒！\n\n"
                 f"💡 发送 '停止资费监控' 可以停止监控\n"
                 f"🔧 可通过修改 config.yml 调整监控参数",
            title="资费监控启动"
        )
        await app.send_message(group, startup_msg)
    
    elif message_text == "停止资费监控":
        if funding_rate_monitor and funding_rate_monitor.is_running:
            await funding_rate_monitor.stop_monitoring()
            await app.send_message(group, "⏹️ **资费监控已停止**")
        else:
            await app.send_message(group, "❌ **资费监控未运行**")
    
    # 添加查看监控状态的命令
    elif message_text == "资费监控状态":
        if funding_rate_monitor and funding_rate_monitor.is_running:
            status_msg = f"✅ **资费监控运行中**\n\n" \
                        f"- 阈值: ±{funding_rate_monitor.threshold}%\n" \
                        f"- 检查间隔: {funding_rate_monitor.check_interval}秒\n" \
                        f"- 最大结果: {funding_rate_monitor.max_results}个"
        else:
            status_msg = "❌ **资费监控已停止**"
        
        await app.send_message(group, status_msg)


# 数据库连接将在首次使用时自动建立