from dataclasses import dataclass
import os
from typing import List, Optional

from dotenv import load_dotenv


@dataclass
class TgBot:
    token: str
    admin_ids: List[int]


@dataclass
class Database:
    dsn: str


@dataclass
class BookingRules:
    schedule_horizon_days: int
    min_booking_notice_minutes: int
    weekly_quota_min_orders: int
    weekly_quota_window_days: int
    quota_block_days: int


@dataclass
class PaymentConfig:
    provider_token: str
    currency: str
    provider: str


@dataclass
class SubscriptionConfig:
    default_days: int


@dataclass
class Config:
    tg_bot: TgBot
    db: Database
    booking: BookingRules
    payment: PaymentConfig
    subscription: SubscriptionConfig


def _parse_admin_ids(raw_value: Optional[str]) -> List[int]:
    if not raw_value:
        return []
    return [int(value) for value in raw_value.split(",") if value.strip()]


def load_config(path: Optional[str] = None) -> Config:
    if path:
        load_dotenv(path)

    return Config(
        tg_bot=TgBot(
            token=os.getenv("BOT_TOKEN", ""),
            admin_ids=_parse_admin_ids(os.getenv("ADMIN_IDS")),
        ),
        db=Database(
            dsn=os.getenv(
                "DATABASE_DSN",
                "postgresql+asyncpg://bot:bot@db:5432/tutor_marketplace",
            )
        ),
        booking=BookingRules(
            schedule_horizon_days=int(os.getenv("SCHEDULE_HORIZON_DAYS", "14")),
            min_booking_notice_minutes=int(os.getenv("MIN_BOOKING_NOTICE_MINUTES", "90")),
            weekly_quota_min_orders=int(os.getenv("WEEKLY_QUOTA_MIN_ORDERS", "5")),
            weekly_quota_window_days=int(os.getenv("WEEKLY_QUOTA_WINDOW_DAYS", "7")),
            quota_block_days=int(os.getenv("QUOTA_BLOCK_DAYS", "90")),
        ),
        payment=PaymentConfig(
            provider_token=os.getenv("PAYMENT_PROVIDER_TOKEN", ""),
            currency=os.getenv("PAYMENT_CURRENCY", "RUB"),
            provider=os.getenv("PAYMENT_PROVIDER", "telegram"),
        ),
        subscription=SubscriptionConfig(
            default_days=int(os.getenv("SUBSCRIPTION_DEFAULT_DAYS", "30")),
        ),
    )
