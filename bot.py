import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.contrib.fsm_storage.memory import MemoryStorage
from tg_bot.config import load_config
from tg_bot.db import create_engine, create_sessionmaker, run_migrations
from tg_bot.db.base import Base
from tg_bot.handlers import register_handlers
from tg_bot.middlewares.active_user import ActiveUserMiddleware
from tg_bot.services.seed import ensure_seed_data

import tg_bot.models  # noqa: F401

logger = logging.getLogger(__name__)


def register_all_filters(dp):
    return None

def register_all_handlers(dp):
    register_handlers(dp)


async def main():
    logging.basicConfig(
        level=logging.INFO,
        format=u'%(filename)s:%(lineno)d #%(levelname)-8s [%(asctime)s] - %(name)s - %(message)s'
    )
    config = load_config(".env")

    bot = Bot(token=config.tg_bot.token, parse_mode="HTML")
    storage = MemoryStorage()
    dp = Dispatcher(bot, storage=storage)
    bot["config"] = config

    dp.middleware.setup(ActiveUserMiddleware())

    engine = create_engine(config.db.dsn)
    sessionmaker = create_sessionmaker(engine)
    bot["db_engine"] = engine
    bot["db_sessionmaker"] = sessionmaker

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    await run_migrations(engine)
    async with sessionmaker() as session:
        await ensure_seed_data(session)

    register_all_filters(dp)
    register_all_handlers(dp)

    try:
        await dp.start_polling()
    finally:
        await dp.storage.close()
        await dp.storage.wait_closed()
        await engine.dispose()
        await bot.session.close()


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.error("Bot stopped!")
