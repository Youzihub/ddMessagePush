"""
统一的配置加载模块
从 config.yml 文件加载所有应用配置
"""
import yaml
import os
from typing import Dict, Any, Optional
from loguru import logger


class ConfigLoader:
    """配置加载器单例类"""
    
    _instance = None
    _config = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(ConfigLoader, cls).__new__(cls)
        return cls._instance
    
    def __init__(self):
        if self._config is None:
            self.load_config()
    
    def load_config(self, config_path: str = "config.yml") -> Dict[str, Any]:
        """加载配置文件"""
        try:
            config_full_path = os.path.join(os.path.dirname(__file__), config_path)
            
            with open(config_full_path, 'r', encoding='utf-8') as f:
                self._config = yaml.safe_load(f)
            
            logger.info(f"配置文件加载成功: {config_full_path}")
            return self._config
            
        except FileNotFoundError:
            logger.error(f"配置文件未找到: {config_path}")
            self._config = {}
            return self._config
        except Exception as e:
            logger.error(f"加载配置文件失败: {e}")
            self._config = {}
            return self._config
    
    def get_config(self) -> Dict[str, Any]:
        """获取完整配置"""
        if self._config is None:
            self.load_config()
        return self._config or {}
    
    def get(self, key: str, default: Any = None) -> Any:
        """获取配置项，支持点分割的嵌套键"""
        config = self.get_config()
        
        keys = key.split('.')
        current = config
        
        try:
            for k in keys:
                current = current[k]
            return current
        except (KeyError, TypeError):
            return default
    
    def get_database_config(self) -> Dict[str, Any]:
        """获取数据库配置"""
        return self.get('database.mysql', {})
    
    def get_bot_config(self) -> Dict[str, Any]:
        """获取机器人配置"""
        return self.get('bot', {})
    
    def get_stream_config(self) -> list:
        """获取Stream配置"""
        return self.get('stream', [])
    
    def get_callback_config(self) -> Dict[str, Any]:
        """获取回调配置"""
        return self.get('callback', {})
    
    def get_arbitrage_config(self) -> Dict[str, Any]:
        """获取套利监控配置"""
        return self.get('modules.arbitrageMonitor', {})
    
    def get_funding_rate_config(self) -> Dict[str, Any]:
        """获取资费监控配置"""
        return self.get('modules.fundingRateMonitor', {})
    
    def get_ai_config(self) -> Dict[str, Any]:
        """获取AI配置"""
        return self.get('ai', {})
    
    def get_app_config(self) -> Dict[str, Any]:
        """获取应用配置"""
        return self.get('app', {})
    
    def get_cache_config(self) -> Dict[str, Any]:
        """获取缓存配置"""
        return self.get('cache', {})
    
    def get_debug_config(self) -> Dict[str, Any]:
        """获取调试配置"""
        return self.get('debug', {})
    
    def get_server_config(self) -> Dict[str, Any]:
        """获取服务器配置"""
        return self.get('server', {})
    
    def get_modules_config(self) -> Dict[str, Any]:
        """获取模块配置"""
        return self.get('modules', {})


# 全局配置实例
config = ConfigLoader()