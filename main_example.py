import pkgutil
import sys
import os
sys.path.append(os.path.join(os.path.dirname(__file__), '.'))
from Dingraia.DingTalk import Dingtalk
from Dingraia.config import Config, Bot, CallBack, CustomStreamConnect, Stream
from Dingraia.saya import Saya
from config_loader import config
import argparse

# 可修改区域 ↓
module_dir = "example_module"  # 如果需要按模块导入，则需要填写
describe = "这里是Dingraia的示例启动文件"
config_file = "config.yml"  # 配置文件路径
# 可修改区域 ↑

def create_dingtalk_config():
    """创建Dingtalk配置"""
    # 构建Bot配置
    bot_config = config.get_bot_config()
    bot = Bot(
        bot_config.get('appKey', ''),
        bot_config.get('appSecret', ''),
        bot_config.get('robotCode', '')
    )
    
    # 构建Stream配置
    stream_configs = config.get_stream_config()
    streams = [Stream(s.get('appKey', ''), s.get('appSecret', '')) for s in stream_configs]
    
    # 构建CallBack配置
    callback_config = config.get_callback_config()
    callback = CallBack(
        callback_config.get('aesKey', ''),
        callback_config.get('token', ''),
        callback_config.get('appKey', '')
    )
    
    # 构建完整配置
    return Config(
        bot=bot,
        stream=streams,
        event_callback=callback
    )

# 使用统一配置加载器创建应用
app = Dingtalk(create_dingtalk_config())


async def access_to_custom_stream_connection(appKey: str, appSecret: str):
    # 这个函数用于自定义Stream连接，如果使用官方Stream服务，不需要实现
    # 如果需要连接到自定义Stream服务（如DingtalkStreamPushForward），请在这里实现
    # 返回格式: {"endpoint": "ws://your-stream-url", "ticket": "your-ticket"}
    return {"endpoint": "", "ticket": ""}


if __name__ == '__main__':  # 为了兼容 `python -m dingraia`， 此操作是必须的
    saya = Saya.current()
    if module_dir:
        error_dict = {}
        with saya.module_context():
            for module_info in pkgutil.iter_modules([module_dir]):
                if module_info.name.startswith("_"):
                    continue
                saya.require(f"{module_dir}.{module_info.name}")
    app.start()
