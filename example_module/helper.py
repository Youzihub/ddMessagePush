from Dingraia.lazy import *

HELP_MARKDOWN = """\
# Price Monitor

### 行情监控
- 命令：`开始任务`
- 描述：开始行情价格监控
- 命令：`停止任务`
- 描述：停止行情价格监控
"""


async def none_message(app: Dingtalk, traceId: TraceId, group: Group):
    if not app.is_send_message(traceId):
        await app.send_message(group, Markdown(HELP_MARKDOWN, title="[Dingraia Help]"))


@channel.use(ListenEvent=ListenerSchema(listening_events=[LoadComplete]))
def init(app: Dingtalk):
    app.message_handle_complete_callback.append(none_message)
