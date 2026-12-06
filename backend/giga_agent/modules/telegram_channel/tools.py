"""Tools for managing Telegram channels/chats through the user's own Telegram bot."""

from __future__ import annotations

import uuid
from typing import Any

from aiogram.exceptions import TelegramAPIError
from langchain.tools import ToolRuntime
from langchain_core.tools import tool
from pydantic import Field

from giga_agent.channels.telegram.bot import create_telegram_bot
from giga_agent.channels.telegram.runtime import get_bot_token
from giga_agent.core.db import get_session_factory
from giga_agent.models.channel import ChannelBotRepository
from giga_agent.utils.langgraph_sdk import get_user_id_from_config

PARSE_MODES = ("HTML", "Markdown", "MarkdownV2", "")


def _owner_id(runtime: ToolRuntime) -> uuid.UUID:
    if runtime is None:
        raise ValueError("Tool runtime is required.")
    user_id = get_user_id_from_config(runtime.config)
    return uuid.UUID(user_id) if isinstance(user_id, str) else user_id


async def _resolve_token(owner_id: uuid.UUID, bot_username: str = "") -> str | None:
    """Token of the owner's enabled Telegram bot (optionally by username)."""
    factory = await get_session_factory()
    async with factory() as session:
        bots = await ChannelBotRepository(session).list_by_user(
            owner_id, channel_type="telegram"
        )
    wanted = bot_username.strip().lstrip("@").lower()
    for bot in bots:
        if not bot.is_enabled:
            continue
        if wanted and (bot.bot_username or "").lower() != wanted:
            continue
        return get_bot_token(bot)
    return None


async def _with_bot(runtime: ToolRuntime, bot_username: str, call):
    """Run ``call(bot)`` with a short-lived aiogram Bot; return dict result/error."""
    token = await _resolve_token(_owner_id(runtime), bot_username)
    if token is None:
        return {
            "error": "Telegram-бот не найден или выключен.",
            "next": "Подключи Telegram-канал в настройках GigaAgent.",
        }
    bot = create_telegram_bot(token)
    try:
        return await call(bot)
    except TelegramAPIError as e:
        return {"error": f"Telegram API: {e}"}
    finally:
        await bot.session.close()


def _chat(chat_id: str) -> str | int:
    """'@name' stays a string; numeric ids become int."""
    value = chat_id.strip()
    if value.lstrip("-").isdigit():
        return int(value)
    value = value.removeprefix("https://t.me/")
    if not value.startswith("@"):
        value = "@" + value
    return value


@tool
async def telegram_channel_check(
    runtime: ToolRuntime,
    chat_id: str = Field(description="@username канала или числовой id."),
    bot_username: str = Field(default="", description="Какой бот (если их несколько)."),
):
    """Проверить канал: доступен ли он боту, является ли бот админом и какие у него права."""

    async def call(bot):
        chat = await bot.get_chat(_chat(chat_id))
        me = await bot.get_me()
        member = await bot.get_chat_member(chat.id, me.id)
        rights = {
            k: v
            for k, v in member.model_dump().items()
            if k.startswith("can_") and isinstance(v, bool)
        }
        return {
            "chat_id": chat.id,
            "title": chat.title,
            "type": chat.type,
            "username": chat.username,
            "bot_status": member.status,
            "rights": rights,
        }

    return await _with_bot(runtime, bot_username, call)


@tool
async def telegram_channel_post(
    runtime: ToolRuntime,
    chat_id: str = Field(description="@username канала или числовой id."),
    text: str = Field(description="Текст поста."),
    parse_mode: str = Field(default="HTML", description="HTML, Markdown, MarkdownV2 или пусто."),
    image_path: str = Field(default="", description="Путь к картинке в sandbox (необязательно)."),
    disable_notification: bool = Field(default=False, description="Тихая отправка."),
    pin: bool = Field(default=False, description="Закрепить пост."),
    bot_username: str = Field(default="", description="Какой бот (если их несколько)."),
):
    """Опубликовать пост в Telegram-канале или чате от имени бота."""
    if parse_mode not in PARSE_MODES:
        return {"error": f"parse_mode должен быть одним из {PARSE_MODES}"}

    async def call(bot):
        target = _chat(chat_id)
        mode = parse_mode or None
        if image_path.strip():
            from aiogram.types import FSInputFile

            msg = await bot.send_photo(
                target,
                FSInputFile(image_path.strip()),
                caption=text,
                parse_mode=mode,
                disable_notification=disable_notification,
            )
        else:
            msg = await bot.send_message(
                target,
                text,
                parse_mode=mode,
                disable_notification=disable_notification,
            )
        if pin:
            await bot.pin_chat_message(msg.chat.id, msg.message_id)
        return {
            "status": "posted",
            "chat_id": msg.chat.id,
            "message_id": msg.message_id,
            "link": f"https://t.me/{msg.chat.username}/{msg.message_id}"
            if msg.chat.username
            else None,
        }

    return await _with_bot(runtime, bot_username, call)


@tool
async def telegram_channel_edit(
    runtime: ToolRuntime,
    chat_id: str = Field(description="@username канала или числовой id."),
    message_id: int = Field(description="id сообщения."),
    text: str = Field(description="Новый текст."),
    parse_mode: str = Field(default="HTML"),
    bot_username: str = Field(default=""),
):
    """Изменить текст ранее опубликованного поста."""

    async def call(bot):
        await bot.edit_message_text(
            text,
            chat_id=_chat(chat_id),
            message_id=message_id,
            parse_mode=parse_mode or None,
        )
        return {"status": "edited", "message_id": message_id}

    return await _with_bot(runtime, bot_username, call)


@tool
async def telegram_channel_delete(
    runtime: ToolRuntime,
    chat_id: str = Field(description="@username канала или числовой id."),
    message_id: int = Field(description="id сообщения."),
    bot_username: str = Field(default=""),
):
    """Удалить пост в канале."""

    async def call(bot):
        await bot.delete_message(_chat(chat_id), message_id)
        return {"status": "deleted", "message_id": message_id}

    return await _with_bot(runtime, bot_username, call)


@tool
async def telegram_channel_pin(
    runtime: ToolRuntime,
    chat_id: str = Field(description="@username канала или числовой id."),
    message_id: int = Field(description="id сообщения."),
    unpin: bool = Field(default=False, description="True — открепить."),
    bot_username: str = Field(default=""),
):
    """Закрепить или открепить пост."""

    async def call(bot):
        target = _chat(chat_id)
        if unpin:
            await bot.unpin_chat_message(target, message_id)
        else:
            await bot.pin_chat_message(target, message_id)
        return {"status": "unpinned" if unpin else "pinned", "message_id": message_id}

    return await _with_bot(runtime, bot_username, call)


TELEGRAM_CHANNEL_TOOLS: list[Any] = [
    telegram_channel_check,
    telegram_channel_post,
    telegram_channel_edit,
    telegram_channel_delete,
    telegram_channel_pin,
]
