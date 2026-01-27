from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine


async def run_migrations(engine: AsyncEngine) -> None:
    async with engine.connect() as connection:
        autocommit_connection = await connection.execution_options(isolation_level="AUTOCOMMIT")
        await autocommit_connection.execute(
            text("ALTER TYPE booking_status ADD VALUE IF NOT EXISTS 'in_progress'")
        )
        await autocommit_connection.execute(
            text(
                """
                DO $$
                BEGIN
                    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'teacher_level') THEN
                        CREATE TYPE teacher_level AS ENUM ('teacher', 'lead_teacher', 'expert_teacher');
                    END IF;
                END
                $$;
                """
            )
        )

    async with engine.begin() as connection:
        await connection.execute(
            text("ALTER TABLE order_requests ADD COLUMN IF NOT EXISTS topic VARCHAR(128)")
        )
        await connection.execute(
            text("ALTER TABLE order_requests ADD COLUMN IF NOT EXISTS desired_start_at TIMESTAMPTZ")
        )
        await connection.execute(
            text("ALTER TABLE order_requests ADD COLUMN IF NOT EXISTS desired_end_at TIMESTAMPTZ")
        )
        await connection.execute(
            text("ALTER TABLE teacher_profiles ADD COLUMN IF NOT EXISTS subscription_start_at TIMESTAMPTZ")
        )
        await connection.execute(
            text("ALTER TABLE teacher_profiles ADD COLUMN IF NOT EXISTS subscription_end_at TIMESTAMPTZ")
        )
        await connection.execute(
            text(
                "ALTER TABLE teacher_profiles ADD COLUMN IF NOT EXISTS level teacher_level DEFAULT 'teacher'"
            )
        )
        await connection.execute(
            text("ALTER TABLE bookings ADD COLUMN IF NOT EXISTS order_request_id INTEGER")
        )
        await connection.execute(
            text("ALTER TABLE bookings ADD COLUMN IF NOT EXISTS paid_at TIMESTAMPTZ")
        )
        await connection.execute(
            text("ALTER TABLE bookings ADD COLUMN IF NOT EXISTS completed_at TIMESTAMPTZ")
        )
        await connection.execute(
            text("ALTER TABLE bookings ADD COLUMN IF NOT EXISTS reserved_slot_ids INTEGER[]")
        )
        await connection.execute(
            text(
                """
                DO $$
                BEGIN
                    IF NOT EXISTS (
                        SELECT 1 FROM pg_constraint WHERE conname = 'bookings_order_request_id_fkey'
                    ) THEN
                        ALTER TABLE bookings
                            ADD CONSTRAINT bookings_order_request_id_fkey
                            FOREIGN KEY (order_request_id)
                            REFERENCES order_requests(id)
                            ON DELETE SET NULL;
                    END IF;
                END
                $$;
                """
            )
        )
