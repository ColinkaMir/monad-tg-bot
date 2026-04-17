from aiogram.types import Chat, User as TelegramUser
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import TelegramChat, User


async def get_or_create_user(
    session: AsyncSession,
    telegram_user: TelegramUser,
    chat: Chat,
) -> User:
    result = await session.execute(select(User).where(User.telegram_user_id == telegram_user.id))
    user = result.scalar_one_or_none()

    if user is None:
        user = User(
            telegram_user_id=telegram_user.id,
            username=telegram_user.username,
            language_code=telegram_user.language_code,
            is_active=True,
        )
        session.add(user)
        await session.flush()
    else:
        user.username = telegram_user.username
        user.language_code = telegram_user.language_code

    chat_result = await session.execute(
        select(TelegramChat).where(TelegramChat.telegram_chat_id == chat.id)
    )
    chat_model = chat_result.scalar_one_or_none()
    if chat_model is None:
        chat_model = TelegramChat(
            user_id=user.id,
            telegram_chat_id=chat.id,
            chat_type=chat.type,
            is_active=True,
        )
        session.add(chat_model)
    else:
        chat_model.user_id = user.id
        chat_model.chat_type = chat.type
        chat_model.is_active = True

    await session.commit()
    await session.refresh(user)
    return user

