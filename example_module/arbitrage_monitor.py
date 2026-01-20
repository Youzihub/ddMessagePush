import sys
import os
import json
import re
from decimal import Decimal, InvalidOperation

import aiohttp
import asyncio
from loguru import logger

sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from Dingraia.lazy import *
from Dingraia.message.chain import MessageChain
from Dingraia.message.element import Markdown
from config_loader import config

API_ENDPOINT = "https://api.binance.com/api/v3/ticker/price"
DEFAULT_BACKUP_ENDPOINT = "https://data-api.binance.vision/api/v3/ticker/price"
PRICE_REGEX = re.compile(r'"price"\s*:\s*"([0-9]+(?:\.[0-9]+)?)"')


class ArbitrageMonitor:
    def __init__(self, app: Dingtalk):
        self.app = app
        self.is_running = False
        self.task = None
        self.current_group = None

        self.arbitrage_config = config.get_arbitrage_config()
        self.check_interval = self.arbitrage_config.get('checkInterval', 300)
        raw_symbols = self.arbitrage_config.get('symbols', ['ETHUSDT'])
        if isinstance(raw_symbols, str):
            raw_symbols = [raw_symbols]
        self.symbols = [symbol.strip().upper() for symbol in raw_symbols if symbol]
        if not self.symbols:
            self.symbols = ['ETHUSDT']

        self.endpoints = self.arbitrage_config.get('endpoints', [API_ENDPOINT, DEFAULT_BACKUP_ENDPOINT])
        logger.info(
            f"行情监控配置: 检查间隔={self.check_interval}秒, 交易对={', '.join(self.symbols)}, 接口={self.endpoints}"
        )

    async def start_monitoring(self):
        """开始监控行情价格"""
        if self.is_running:
            return

        self.is_running = True
        logger.info(f"开始行情价格监控，每{self.check_interval}秒获取一次数据")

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
        logger.info("行情价格监控已停止")

    async def _monitoring_loop(self):
        """监控循环"""
        while self.is_running:
            try:
                quotes = await self._fetch_quotes()
                if quotes:
                    message = self._format_quotes(quotes)
                    await self._broadcast_message(message)
                else:
                    logger.info("未获取到任何行情数据")

                await asyncio.sleep(self.check_interval)

            except Exception as e:
                logger.error(f"行情监控循环出错: {e}")
                await asyncio.sleep(60)

    async def _fetch_quotes(self):
        """从 Binance 接口获取行情数据，兼容证书和非JSON响应"""
        quotes = []
        connector = aiohttp.TCPConnector(ssl=False)
        headers = {
            'User-Agent': 'Mozilla/5.0 (compatible; PriceMonitor/1.0)',
            'Accept': 'application/json,text/plain;q=0.9,*/*;q=0.8'
        }
        async with aiohttp.ClientSession(connector=connector, headers=headers) as session:
            for symbol in self.symbols:
                price_info = None
                for endpoint in self.endpoints:
                    try:
                        async with session.get(endpoint, params={'symbol': symbol}, timeout=10, allow_redirects=True) as response:
                            text = await response.text()
                            if response.status != 200:
                                logger.warning(f"获取 {symbol} 价格失败，接口 {endpoint} HTTP {response.status}: {text[:120]}")
                                continue

                            payload = self._parse_payload(text)
                            if not payload:
                                logger.warning(f"解析 {symbol} 价格失败，响应内容: {text[:120]}")
                                continue

                            price = payload.get('price')
                            if price is None:
                                logger.warning(f"接口 {endpoint} 返回数据缺少 price 字段: {payload}")
                                continue

                            try:
                                price_decimal = Decimal(str(price))
                            except (InvalidOperation, TypeError) as parse_error:
                                logger.warning(f"解析 {symbol} 价格失败: {parse_error}")
                                continue

                            price_info = {'symbol': symbol, 'price': price_decimal, 'endpoint': endpoint}
                            break
                    except asyncio.TimeoutError:
                        logger.warning(f"接口 {endpoint} 获取 {symbol} 价格超时")
                    except aiohttp.ClientError as client_error:
                        logger.warning(f"接口 {endpoint} 请求 {symbol} 价格发生错误: {client_error}")

                if price_info:
                    quotes.append(price_info)
        return quotes

    @staticmethod
    def _parse_payload(text: str):
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            match = PRICE_REGEX.search(text)
            if match:
                return {'price': match.group(1)}
        return None

    @staticmethod
    def _format_price(price: Decimal) -> str:
        price_str = f"{price.normalize():f}"
        if '.' in price_str:
            price_str = price_str.rstrip('0').rstrip('.')
        return price_str

    def _format_quotes(self, quotes):
        lines = []
        for item in quotes:
            price_text = self._format_price(item['price'])
            lines.append(f"交易对：{item['symbol']} 当前价格：{price_text}")
        return "\n".join(lines)

    async def _send_webhook_fallback(self, message: str):
        """直接使用webhook发送消息作为降级方案"""
        webhook_url = "https://oapi.dingtalk.com/robot/send?access_token=b055906a34803d1522e69a5d220369820d4fe0083a9b2b96c18d5c6fd25ae820"

        payload = {
            "msgtype": "markdown",
            "markdown": {
                "title": "行情价格提醒",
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
        retry_delay = 2

        for attempt in range(1, max_retries + 1):
            try:
                if self.current_group:
                    markdown_msg = Markdown(
                        title="行情价格提醒",
                        text=message
                    )

                    await self.app.send_message(self.current_group, markdown_msg)
                    logger.info(f"成功推送行情消息到群组 (尝试 {attempt}/{max_retries})")
                    logger.debug(f"消息内容:\n{message}")
                    return
                else:
                    logger.warning("没有可用的群组发送消息")
                    return

            except Exception as e:
                logger.error(f"广播消息失败 (尝试 {attempt}/{max_retries}): {e}")
                if attempt < max_retries:
                    await asyncio.sleep(retry_delay)
                else:
                    logger.error(f"消息发送最终失败:\n{message}")
                    await self._send_webhook_fallback(message)


arbitrage_monitor = None


@channel.use(ListenerSchema(listening_events=[GroupMessage]))
async def handle_group_message(app: Dingtalk, group: Group, message: MessageChain):
    """处理群组消息，通过'开始任务'命令启动监控"""
    global arbitrage_monitor

    if str(message).strip() == "开始任务":
        if arbitrage_monitor is None:
            arbitrage_monitor = ArbitrageMonitor(app)

        arbitrage_monitor.current_group = group

        if arbitrage_monitor.is_running:
            await arbitrage_monitor.stop_monitoring()
            await asyncio.sleep(1)

        await arbitrage_monitor.start_monitoring()

        interval_minutes = arbitrage_monitor.check_interval // 60
        interval_display = f"{interval_minutes}分钟" if interval_minutes > 0 else f"{arbitrage_monitor.check_interval}秒"

        startup_lines = [
            "🤖 **行情监控已启动**",
            f"- 监控间隔: {interval_display}",
            f"- 交易对: {', '.join(arbitrage_monitor.symbols)}",
            "系统将自动推送最新价格！",
            "💡 发送 '停止任务' 可以停止监控"
        ]

        startup_msg = Markdown(
            text="\n".join(startup_lines),
            title="行情监控启动"
        )
        await app.send_message(group, startup_msg)

    elif str(message).strip() == "停止任务":
        if arbitrage_monitor and arbitrage_monitor.is_running:
            await arbitrage_monitor.stop_monitoring()
            await app.send_message(group, "⏹️ **行情监控已停止**")
        else:
            await app.send_message(group, "❌ **监控未运行**")


# 数据库连接已移除，改为直接调用外部行情 API
