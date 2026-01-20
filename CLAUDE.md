# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**Dingraia** is a Python-based DingTalk bot framework supporting both HTTP and Stream connection modes. It specializes in creating DingTalk group chat bots with AI integration, file processing, and various message types. The project includes a financial arbitrage monitoring system with MySQL database integration.

## Development Environment Setup

### Installation
```bash
pip install -r requirements.txt
```

### Key Dependencies
- Python >3.7
- aiohttp (web framework)
- websockets (Stream mode)
- pycryptodome (encryption)
- loguru (logging)
- rich (console output)
- aiomysql (database connectivity)

## Essential Development Commands

### Running Applications
```bash
# Main application with command line arguments
python main_example.py -k <AppKey> -s <AppSecret>

# Debug mode with file monitoring (auto-restart on file changes)
python -m dingraia.debug main.py

# Console mode for API testing and interactive development
python -m dingraia

# Configuration-based startup (recommended)
python main_example.py  # Uses config.yml automatically
```

### Database Operations
```bash
# Debug database duplicate records
python debug_duplicate_records.py

# Test MySQL connectivity and arbitrage monitoring
# Triggered via DingTalk: "开始任务" / "停止任务"
```

### Testing and Debugging
```bash
# Enable debug mode via environment
set DEBUG=1  # Windows
export DEBUG=1  # Linux/macOS

# Create debug mode file (alternative)
touch dingraia_debug.mode

# Database connection testing
python -c "from database.mysql_client import mysql_client; import asyncio; asyncio.run(mysql_client.connect())"
```

## Architecture Overview

### Core Framework Structure
The framework uses a **Saya module system** (inspired by Graia) for dynamic module loading, combined with an **event-driven architecture** for message handling.

**Key Architectural Components:**
- `Dingraia/DingTalk.py` - Core application class with message routing
- `Dingraia/saya/` - Module loading system with context management
- `Dingraia/event/` - Event processing pipeline (GroupMessage, AiAssistantMessage)
- `Dingraia/message/` - Message chain and element handling
- `config_loader.py` - Centralized YAML configuration management

### Configuration Architecture
The system uses a **centralized configuration approach** through `config.yml`:
- **Bot Configuration**: AppKey, AppSecret, webhook tokens
- **Connection Modes**: Stream (WebSocket), HTTP callbacks, or dual mode
- **Database Integration**: MySQL connection pooling with retry logic
- **Module Management**: Selective module loading via configuration
- **AI Services**: Multiple provider support (DeepSeek, Ollama, SiliconFlow)

### Message Flow Architecture
```
DingTalk Event → Stream/HTTP → Dingraia Core → Saya Router → Module Handler → Response
```

**Critical Message Handling Pattern:**
```python
@channel.use(ListenerSchema(listening_events=[GroupMessage]))
async def handler(app: Dingtalk, group: Group, message: MessageChain):
    # Message processing logic
    await app.send_message(group, response)
```

## Database Integration

### MySQL Client Pattern
The `database/mysql_client.py` implements:
- **Connection pooling** with automatic reconnection
- **Retry mechanisms** for connection failures
- **Arbitrage opportunity monitoring** with time-windowed queries
- **Failover messaging** via direct webhook calls

**Key Database Operations:**
```python
# Get high-APR opportunities with retry logic
opportunities = await mysql_client.get_high_apr_opportunities()

# Automatic reconnection on connection loss
await mysql_client.reconnect()
```

## Module Development Patterns

### Standard Module Structure
All bot modules follow this pattern:
```python
from dingraia.lazy import *

@channel.use(ListenerSchema(listening_events=[GroupMessage]))
async def your_function(app: Dingtalk, group: Group, message: MessageChain):
    if str(message) == "trigger":
        await app.send_message(group, response)
```

### Message Types and Elements
- **Text**: Plain text and MessageChain objects
- **Markdown**: With dtmd:// protocol links
- **ActionCard**: Interactive cards with buttons
- **Files**: Images, videos, documents with SHA-256 caching
- **AI Cards**: Streaming updates with real-time content

### Error Handling and Resilience
The framework implements **3-tier fallback mechanisms**:
1. **Primary**: Framework send_message API
2. **Secondary**: Direct webhook HTTP POST
3. **Tertiary**: Plain text fallback messaging

## Configuration Management

### config.yml Structure
```yaml
# Core bot configuration
bot:
  appKey: "your_app_key"
  appSecret: "your_app_secret"
  groupWebhookAccessToken: "webhook_token"

# Connection modes
stream: [...]  # WebSocket connections
callback: {...}  # HTTP webhook validation

# Database integration
database:
  mysql: {...}  # Connection pooling settings

# Module management
modules:
  enabled: ["example_module.arbitrage_monitor", ...]
```

### Environment-Based Configuration
- Set `DEBUG=1` for verbose logging
- Create `dingraia_debug.mode` file for debug mode
- Use `NoImportModule` to disable module loading

## AI集成架构

框架支持**多个AI提供商**，具有：
- **负载均衡** 跨多个API密钥
- **上下文隔离** 按用户
- **流式响应** 通过AI卡片
- **历史管理** 带重置功能

**AI提供商配置：**
```python
# AI助手集成示例
from Dingraia.aiAPI import OpenAI
currentAI = OpenAI("api_key")

@channel.use(ListenEvent=ListenerSchema(listening_events=[AiAssistantMessage]))
async def ai_handler(app: Dingtalk, event: AiAssistantMessage):
    response = await currentAI.ask(str(event.message), event.sender)
    await app.assistant_send_ai_card(event, card=response)
```

## 金融监控系统

### 套利监控架构
`example_module/arbitrage_monitor.py` 实现：
- **时间窗口数据查询**（5分钟间隔）
- **基于APR的机会排名** 带过滤
- **自动消息广播** 带重试逻辑
- **MySQL连接恢复** 用于长期监控

**关键命令：**
- "开始任务" - 以配置的间隔开始监控
- "停止任务" - 优雅停止监控

### 数据库查询模式
```sql
-- 带APR排序的时间窗口机会
SELECT strategy_type, exchanges, symbols, expected_profit, profit_rate, risk_level, details, updated_at
FROM arbitrage_opportunities 
WHERE updated_at >= %s AND updated_at < DATE_ADD(%s, INTERVAL 5 MINUTE)
AND strategy_type NOT LIKE '%合约负向%'
ORDER BY CAST(JSON_EXTRACT(details, '$.apr') AS DECIMAL(10,6)) DESC
LIMIT 5
```

## 调试和监控

### 内置调试功能
- **文件监控**：代码变更时自动重启
- **详细回调日志** 在调试模式下
- **连接状态监控** 带自动恢复
- **消息投递确认** 带故障转移机制

### 常用测试命令
- 发送数学表达式（如 "1+1"）测试计算器
- 发送 "/md" 测试 Markdown 卡片渲染
- 发送 "/ai <问题>" 获取AI助手响应
- 使用 "开始任务"/"停止任务" 测试监控系统

## 安全和速率限制

### 重要限制
- **企业机器人权限** 需要钉钉开发者权限
- **API速率限制**：免费组织每天5000次API调用，3000次webhook
- **文件上传缓存**：基于SHA-256的去重
- **消息投递**：内置用户响应等待，带超时处理

## Stream协议扩展

框架支持通过 `CustomStreamConnect` 实现**自定义Stream连接**，可与外部服务如 `DingtalkStreamPushForward` 集成以实现事件多播。

**自定义Stream配置：**
```python
app.stream_connect = CustomStreamConnect(
    StreamUrl="ws://localhost:12430",
    SignHandler="https://localhost:12430/v1.0/gateway/connections/open"
)
```