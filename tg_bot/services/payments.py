from __future__ import annotations

from typing import Optional

from aiogram.types import LabeledPrice


def build_booking_payload(booking_id: int) -> str:
    return f"booking:{booking_id}"


def parse_booking_payload(payload: str) -> Optional[int]:
    if not payload:
        return None
    parts = payload.split(":")
    if len(parts) != 2 or parts[0] != "booking":
        return None
    try:
        return int(parts[1])
    except ValueError:
        return None


async def send_booking_invoice(bot, *, chat_id: int, booking, config) -> bool:
    provider_token = config.payment.provider_token
    if not provider_token:
        return False

    amount = int(booking.price_amount) * 100
    prices = [LabeledPrice(label=f"Заказ #{booking.id}", amount=amount)]
    currency = booking.currency or config.payment.currency
    await bot.send_invoice(
        chat_id=chat_id,
        title="Оплата заказа",
        description=f"Оплата заказа #{booking.id}",
        payload=build_booking_payload(booking.id),
        provider_token=provider_token,
        currency=currency,
        prices=prices,
        start_parameter=f"booking-{booking.id}",
    )
    return True
