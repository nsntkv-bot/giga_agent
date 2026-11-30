from __future__ import annotations

from typing import List

from langchain_core.tools import BaseTool

from giga_agent.core.agent.base import BaseAgent
from giga_agent.core.agent.connectors.tools import CALL_TOOL_NAME, GET_INFO_TOOL_NAME
from giga_agent.core.module import BaseModule
from giga_agent.models.users import UserShort

TELEGRAM_CHANNEL_CONNECTOR = "telegram_channel"

INSTRUCTIONS = f"""
# Управление Telegram-каналами

Инструменты вызываются через коннектор `{TELEGRAM_CHANNEL_CONNECTOR}`: сначала
`{GET_INFO_TOOL_NAME}(connector='{TELEGRAM_CHANNEL_CONNECTOR}')`, затем
`{CALL_TOOL_NAME}(connector='{TELEGRAM_CHANNEL_CONNECTOR}', tool='<имя>', params='<JSON>')`.

- `telegram_channel_check(chat_id)` — доступ бота к каналу, статус и права.
- `telegram_channel_post(chat_id, text, parse_mode, image_path, pin)` — опубликовать пост.
- `telegram_channel_edit` / `telegram_channel_delete` / `telegram_channel_pin` — править, удалять, закреплять.

Работает от имени подключённого Telegram-бота пользователя; бот должен быть админом канала.
Перед публикацией и удалением убедись, что текст и канал подтверждены пользователем.
""".strip()


class TelegramChannelModule(BaseModule):
    id: str = TELEGRAM_CHANNEL_CONNECTOR
    label: str = "Telegram-каналы"
    description: str = "Публикация и управление постами в Telegram-каналах через бота (aiogram)"
    icon: str = "Send"
    lazy_tools: bool = True

    async def _get_tools(
        self, user: UserShort | None, agent: BaseAgent, *, config=None, **kwargs
    ) -> List[BaseTool]:
        _ = user, agent, config, kwargs
        from giga_agent.modules.telegram_channel.tools import TELEGRAM_CHANNEL_TOOLS

        return list(TELEGRAM_CHANNEL_TOOLS)

    async def get_instructions(self, user, agent, state=None, config=None, **kwargs):
        _ = user, agent, state, config, kwargs
        return INSTRUCTIONS
