# Dingraia - 钉钉机器人框架
# 版本信息和主要模块导入

from .DingTalk import Dingtalk
from .config import Config, Bot, CallBack, CustomStreamConnect, Stream
from .VERSION import VERSION

__version__ = VERSION
__all__ = ['Dingtalk', 'Config', 'Bot', 'CallBack', 'CustomStreamConnect', 'Stream', 'VERSION']