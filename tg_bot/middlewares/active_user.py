from aiogram.dispatcher.handler import CancelHandler
from aiogram.dispatcher.middlewares import BaseMiddleware
from sqlalchemy import select

from tg_bot.models import User


class ActiveUserMiddleware(BaseMiddleware):
    async def on_pre_process_message(self, message, data):
        user = await _get_user(message.bot, message.from_user.id)
        if user is not None and not user.is_active:
            await message.answer("Ваш аккаунт заблокирован. Обратитесь к администратору.")
            raise CancelHandler()

    async def on_pre_process_callback_query(self, callback_query, data):
        user = await _get_user(callback_query.bot, callback_query.from_user.id)
        if user is not None and not user.is_active:
            await callback_query.answer("Ваш аккаунт заблокирован.", show_alert=True)
            raise CancelHandler()


async def _get_user(bot, tg_user_id: int):
    config = bot.get("config")
    if config and tg_user_id in config.tg_bot.admin_ids:
        return None
    sessionmaker = bot.get("db_sessionmaker")
    if sessionmaker is None:
        return None
    async with sessionmaker() as session:
        result = await session.execute(select(User).where(User.tg_user_id == tg_user_id))
        return result.scalar_one_or_none()
