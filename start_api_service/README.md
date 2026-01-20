# DingTalk API Service

钉钉消息转发API服务 - 生产环境版本

## 快速开始

### 1. 安装依赖
```bash
pip install -r requirements.txt
```

### 2. 配置
编辑 `config.yml` 文件：
- `token`: API认证令牌
- `target_group_webhook`: 钉钉机器人webhook地址

### 3. 启动服务
Windows:
```bash
start.bat
```

Linux/Mac:
```bash
chmod +x start.sh
./start.sh
```

## API接口

### 发送消息
**POST** `/api/message/send`

#### 请求头
```
Authorization: Bearer YOUR_TOKEN
Content-Type: application/json
```

#### 请求示例

##### 文本消息
```json
{
  "text": "消息内容",
  "type": "text"
}
```

##### Markdown消息
```json
{
  "type": "markdown",
  "title": "标题",
  "text": "# 一级标题\n\n**加粗文本**"
}
```

##### @用户
```json
{
  "text": "消息内容",
  "type": "text",
  "at_mobiles": ["13812345678"],
  "at_userids": ["user123"],
  "at_all": false
}
```

### 健康检查
**GET** `/health`

## 目录结构
```
start_api_service/
├── api_server.py      # 主程序
├── config.yml         # 配置文件
├── requirements.txt   # 依赖包
├── start.bat         # Windows启动脚本
├── start.sh          # Linux启动脚本
├── logs/             # 日志目录（自动创建）
└── README.md         # 本文档
```

## 日志
日志文件保存在 `logs/` 目录，自动按天轮转，保留7天。

## 注意事项
- 确保防火墙允许8080端口
- 生产环境建议使用nginx反向代理
- 定期检查日志文件大小