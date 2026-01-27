import asyncio

from tg_bot.config import load_config
from tg_bot.db.base import Base
from tg_bot.db.engine import create_engine, create_sessionmaker
from tg_bot.db.migrations import run_migrations
from tg_bot.services.seed import ensure_seed_data
import tg_bot.models  # noqa: F401


async def main() -> None:
    config = load_config(".env")
    engine = create_engine(config.db.dsn)
    sessionmaker = create_sessionmaker(engine)

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    await run_migrations(engine)

    async with sessionmaker() as session:
        await ensure_seed_data(session)

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
