"""Add business days to a date."""

from datetime import date, timedelta


def add_business_days(start: date, days: int, holidays: set[date] | None = None) -> date:
    if days < 0:
        raise ValueError("days must be >= 0")
    # BUG: blindly adds calendar days without skipping weekends or holidays
    return start + timedelta(days=days)
