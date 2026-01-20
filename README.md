# CLAUDE.md

本文件为Claude Code (claude.ai/code)在此代码库中工作时提供指导。

## 项目概述

**Dingraia** 是一个基于Python的钉钉机器人框架，支持HTTP和Stream连接模式。它专为创建钉钉群聊对话机器人而设计，支持AI集成、文件处理和各种消息类型。

## 开发环境设置

### 安装
```bash
pip install -r requirements.txt
```

### 主要依赖
- Python >3.7
- aiohttp (web框架)
- websockets (Stream模式)
- pycryptodome (加密)
- loguru (日志)
- rich (控制台输出)

## 常用开发命令

### 运行应用程序
```bash
# 主入口点，使用命令行参数
python main_example.py -k <AppKey> -s <AppSecret>

# 调试模式，带文件监控（文件变更时自动重启）
python -m dingraia.debug main.py

# 控制台模式，用于API测试和交互式开发
python -m dingraia

# 快速设置向导（如果可用）
python quickSetup.py
```

### 测试和调试
```bash
# 设置调试环境变量
# Windows PowerShell:
$env:DEBUG=1

# Linux/macOS:
export DEBUG=1

# 创建调试模式文件（替代方法）
touch dingraia_debug.mode
```

### 包开发
```bash
# 以开发模式安装
pip install -e .

# 构建包
python setup.py sdist bdist_wheel
```

## 运行应用程序

### 开发模式
```bash
# 使用命令行参数运行
python main_example.py -k <AppKey> -s <AppSecret>

# 调试模式，带文件监控
python -m dingraia.debug main.py

# 控制台模式，用于API测试
python -m dingraia
```

### 环境变量
- 设置 `DEBUG=1` 启用详细日志
- 创建 `dingraia_debug.mode` 文件启用调试模式

## 项目架构

### 核心结构
- `Dingraia/` - 主框架包
  - `DingTalk.py` - 核心应用类，包含机器人功能
  - `config.py` - 配置类 (Bot, Stream, CallBack)
  - `saya/` - 受Graia启发的模块加载系统
  - `aiAPI/` - AI服务集成 (DeepSeek, Ollama, SiliconFlow)
  - `event/` - 事件处理系统
  - `message/` - 消息链和元素类
  - `element.py` - 消息元素 (文件, 图片, Markdown等)

### 示例模块
- `example_module/` - 示例机器人模块
  - `AiAssistant.py` - AI助手集成示例
  - `Calc.py` - 计算器功能
  - `Messages.py` - 消息处理示例

## 关键开发模式

### 模块结构
所有机器人模块都遵循此模式:
```python
from dingraia.lazy import *

@channel.use(ListenerSchema(listening_events=[GroupMessage]))
async def your_function(app: Dingtalk, group: Group, message: MessageChain):
    if str(message) == "trigger":
        await app.send_message(group, "response")
```

### 支持的消息类型
- 纯文本和消息链
- 带dtmd://协议链接的Markdown
- 带按钮的ActionCard
- 文件上传 (图片, 视频, 文档)
- 带流式更新的AI卡片

### 连接模式
- **HTTP模式**: 使用带回调验证的webhooks
- **Stream模式**: WebSocket连接 (推荐)
- **双重模式**: 同时使用HTTP和Stream

## 配置

### 基本配置
```python
app = Dingtalk(Config(
    bot=Bot('AppKey', 'AppSecret', 'robotCode'),
    stream=[Stream('AppKey', 'AppSecret')],  # Stream模式
    event_callback=CallBack("AesKey", "Token", "CropId")  # HTTP模式
))
```

### AI集成
在模块中使用 `dingraia.aiAPI` 配置AI服务:
- OpenAI兼容的API
- 多API密钥负载均衡
- 上下文管理和用户隔离

## 测试和调试

### 可用测试命令
- 发送计算表达式 (例如 "1+1") 测试计算器
- 发送 "/md" 测试Markdown卡片
- 发送 "/ai <问题>" 获取AI回复 (如果已配置)

### 调试功能
- 文件监控自动重启: `python -m dingraia.debug main.py`
- 调试模式下的详细回调日志
- 内置错误处理，提供用户友好的消息

## 重要说明

- **安全性**: 使用企业内部机器人，需要适当的钉钉开发者权限
- **速率限制**: 免费组织有API限制 (5000次API调用, 3000个webhooks)
- **文件缓存**: 基于SHA-256的自动文件上传缓存
- **上下文管理**: AI对话按用户隔离，自动历史管理
- **消息等待**: 内置用户响应等待，支持超时

## 模块加载

使用Saya模块系统进行动态加载:
```python
saya = Saya.current()
with saya.module_context():
    saya.require("example_module.your_module")
```

## Stream协议支持

框架通过 `CustomStreamConnect` 支持自定义Stream连接，用于与 `DingtalkStreamPushForward` 等外部服务集成。