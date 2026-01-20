#!/usr/bin/env python3
"""
钉钉消息API转发服务
生产环境版本 - 无测试代码
"""
import asyncio
import json
import os
import sys
import re
from pathlib import Path
from urllib.parse import urlparse
from aiohttp import web, ClientSession
from loguru import logger
import yaml


class DingTalkAPIServer:
    def __init__(self, config_path='config.yml'):
        """初始化API服务器"""
        self.config = self.load_config(config_path)
        self.app = web.Application()
        self.setup_routes()
        self.setup_logger()
        
    def load_config(self, config_path):
        """加载配置文件"""
        config_file = Path(config_path)
        if not config_file.exists():
            # 如果当前目录没有配置文件，尝试父目录
            parent_config = Path(__file__).parent.parent / 'config.yml'
            if parent_config.exists():
                config_file = parent_config
            else:
                logger.error(f"配置文件不存在: {config_path}")
                sys.exit(1)
                
        with open(config_file, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)
        return config
    
    def setup_logger(self):
        """配置日志"""
        log_dir = Path(__file__).parent / 'logs'
        log_dir.mkdir(exist_ok=True)
        
        # 添加文件日志
        logger.add(
            log_dir / "api_server_{time}.log",
            rotation="1 day",
            retention="7 days",
            level="INFO",
            format="{time:YYYY-MM-DD HH:mm:ss} | {level} | {message}"
        )
        
    def setup_routes(self):
        """设置路由"""
        self.app.router.add_post('/api/message/send', self.handle_message)
        self.app.router.add_get('/health', self.health_check)
        self.app.router.add_get('/', self.index)
        
    async def index(self, request):
        """首页"""
        return web.Response(text="DingTalk API Server is running", status=200)
        
    async def validate_token(self, request):
        """验证API Token"""
        api_config = self.config.get('api_server', {})
        expected_token = api_config.get('token')
        
        # 如果没配置token，跳过验证
        if not expected_token or expected_token == "":
            return True
            
        # 从Header获取token
        auth_header = request.headers.get('Authorization', '')
        if auth_header.startswith('Bearer '):
            provided_token = auth_header[7:]
            return provided_token == expected_token
        return False
    
    def validate_webhook_url(self, webhook_url):
        """验证 webhook URL 是否有效"""
        if not webhook_url:
            return False, "Webhook URL 不能为空"

        try:
            # 解析 URL
            parsed = urlparse(webhook_url)

            # 检查是否为有效的 URL 格式
            if not parsed.scheme or not parsed.netloc:
                return False, "无效的 URL 格式"

            # 检查是否为钉钉官方域名（安全考虑）
            allowed_domains = ['oapi.dingtalk.com', 'api.dingtalk.com']
            if parsed.netloc not in allowed_domains:
                return False, f"不允许的域名: {parsed.netloc}，仅支持钉钉官方域名"

            # 检查是否包含 access_token
            if 'access_token' not in webhook_url:
                return False, "Webhook URL 必须包含 access_token 参数"

            return True, "URL 验证通过"

        except Exception as e:
            return False, f"URL 验证失败: {str(e)}"

    def get_webhook_url(self, request_data, api_config):
        """动态获取 webhook URL"""
        # 1. 优先使用请求参数中的 group_webhook
        webhook_url = request_data.get('group_webhook')
        source = "请求参数"

        # 2. 如果请求中没有提供，则使用配置文件中的默认值
        if not webhook_url:
            webhook_url = api_config.get('target_group_webhook')
            source = "配置文件"

        # 3. 验证 webhook URL
        is_valid, message = self.validate_webhook_url(webhook_url)
        if not is_valid:
            raise ValueError(f"Webhook URL 验证失败 ({source}): {message}")

        return webhook_url, source

    def mask_webhook_url(self, webhook_url):
        """对 webhook URL 进行脱敏处理，用于日志记录"""
        if not webhook_url:
            return "无"

        # 隐藏 access_token 的大部分内容，只显示前4位和后4位
        try:
            if 'access_token=' in webhook_url:
                parts = webhook_url.split('access_token=')
                if len(parts) == 2:
                    token_part = parts[1].split('&')[0]  # 获取 token 部分（去除后续参数）
                    if len(token_part) > 8:
                        masked_token = token_part[:4] + '*' * (len(token_part) - 8) + token_part[-4:]
                        return webhook_url.replace(token_part, masked_token)
            return webhook_url
        except:
            return "URL格式异常"

    async def send_to_dingtalk(self, webhook_url, message_data):
        """发送消息到钉钉webhook"""
        try:
            async with ClientSession() as session:
                async with session.post(webhook_url, json=message_data, timeout=10) as response:
                    result = await response.json()
                    if result.get('errcode') == 0:
                        return True, "发送成功"
                    else:
                        return False, result.get('errmsg', '未知错误')
        except asyncio.TimeoutError:
            return False, "请求超时"
        except Exception as e:
            return False, str(e)
    
    async def handle_message(self, request):
        """处理消息发送请求"""
        client_ip = request.remote
        
        try:
            # 验证Token
            if not await self.validate_token(request):
                logger.warning(f"未授权访问来自: {client_ip}")
                return web.json_response({
                    'code': 401,
                    'message': 'Unauthorized'
                }, status=401)
            
            # 解析请求数据
            data = await request.json()
            text = data.get('text')
            msg_type = data.get('type', 'text')

            if not text:
                return web.json_response({
                    'code': 400,
                    'message': 'Missing required field: text'
                }, status=400)

            # 动态获取 webhook URL
            api_config = self.config.get('api_server', {})
            try:
                webhook_url, url_source = self.get_webhook_url(data, api_config)
                masked_url = self.mask_webhook_url(webhook_url)
                logger.info(f"使用 webhook URL ({url_source}): {masked_url}")
            except ValueError as e:
                logger.error(f"Webhook URL 配置错误: {e}")
                return web.json_response({
                    'code': 400,
                    'message': str(e)
                }, status=400)
            
            # 获取@相关参数
            at_mobiles = data.get('at_mobiles', [])
            at_userids = data.get('at_userids', [])
            at_all = data.get('at_all', False)
            
            # 如果有@用户，在消息文本中添加@标记
            if at_mobiles:
                at_text = ' '.join([f'@{mobile}' for mobile in at_mobiles])
                text = f"{at_text} {text}"
            
            # 构造钉钉消息
            if msg_type == 'markdown':
                title = data.get('title', '消息通知')
                message_data = {
                    "msgtype": "markdown",
                    "markdown": {
                        "title": title,
                        "text": text
                    }
                }
            else:
                # 文本消息
                message_data = {
                    "msgtype": "text",
                    "text": {
                        "content": text
                    }
                }
            
            # 添加@功能
            if at_mobiles or at_userids or at_all:
                message_data['at'] = {}
                if at_mobiles:
                    message_data['at']['atMobiles'] = at_mobiles
                if at_userids:
                    message_data['at']['atUserIds'] = at_userids
                if at_all:
                    message_data['at']['isAtAll'] = at_all
            
            # 发送到钉钉
            success, msg = await self.send_to_dingtalk(webhook_url, message_data)

            if success:
                logger.info(f"消息发送成功 [{client_ip}] -> [{url_source}]: {text[:50]}...")
                return web.json_response({
                    'code': 0,
                    'message': 'success',
                    'data': {
                        'text': text[:100] if len(text) > 100 else text,
                        'type': msg_type,
                        'webhook_source': url_source,
                        'target_webhook': self.mask_webhook_url(webhook_url)
                    }
                })
            else:
                logger.error(f"消息发送失败 [{client_ip}] -> [{url_source}]: {msg}")
                return web.json_response({
                    'code': 500,
                    'message': f'Send failed: {msg}',
                    'data': {
                        'webhook_source': url_source,
                        'target_webhook': self.mask_webhook_url(webhook_url)
                    }
                }, status=500)
                
        except json.JSONDecodeError:
            logger.warning(f"无效的JSON请求来自: {client_ip}")
            return web.json_response({
                'code': 400,
                'message': 'Invalid JSON'
            }, status=400)
        except Exception as e:
            logger.error(f"处理消息失败 [{client_ip}]: {e}")
            return web.json_response({
                'code': 500,
                'message': f'Internal error: {str(e)}'
            }, status=500)
    
    async def health_check(self, request):
        """健康检查接口"""
        return web.json_response({
            'status': 'healthy',
            'service': 'DingTalk API Gateway',
            'version': '1.0.0'
        })
    
    async def start(self):
        """启动服务器"""
        api_config = self.config.get('api_server', {})
        
        # 检查是否启用
        if not api_config.get('enabled', True):
            logger.warning("API服务器未启用（config.yml中enabled=false）")
            return
            
        host = api_config.get('host', '0.0.0.0')
        port = api_config.get('port', 8080)
        
        # 启动Web服务器
        runner = web.AppRunner(self.app)
        await runner.setup()
        site = web.TCPSite(runner, host, port)
        await site.start()
        
        logger.info("="*60)
        logger.info("钉钉API转发服务已启动")
        logger.info(f"服务地址: http://{host}:{port}")
        logger.info(f"健康检查: http://{host}:{port}/health")
        logger.info(f"消息发送: POST http://{host}:{port}/api/message/send")
        logger.info("="*60)
        
        # 保持运行
        try:
            await asyncio.Event().wait()
        except KeyboardInterrupt:
            logger.info("服务正在关闭...")


async def main():
    """主函数"""
    try:
        # 支持从命令行指定配置文件
        config_path = sys.argv[1] if len(sys.argv) > 1 else 'config.yml'
        server = DingTalkAPIServer(config_path)
        await server.start()
    except Exception as e:
        logger.error(f"服务启动失败: {e}")
        sys.exit(1)


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("服务已停止")