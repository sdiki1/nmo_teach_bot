import asyncio

from tg_bot.config import load_config
from tg_bot.db.base import Base
from tg_bot.db.engine import create_engine
import tg_bot.models  # noqa: F401


async def main() -> None:
    config = load_config(".env")
    engine = create_engine(config.db.dsn)

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
