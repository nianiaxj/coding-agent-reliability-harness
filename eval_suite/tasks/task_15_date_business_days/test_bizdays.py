from datetime import date
import pytest
from bizdays import add_business_days


def test_skip_weekend():
    # 2026-01-02 is Friday -> +1 biz day = Monday 2026-01-05
    assert add_business_days(date(2026, 1, 2), 1) == date(2026, 1, 5)


def test_skip_holidays():
    holidays = {date(2026, 1, 5)}
    assert add_business_days(date(2026, 1, 2), 1, holidays=holidays) == date(2026, 1, 6)


def test_zero_days_and_negative():
    assert add_business_days(date(2026, 1, 2), 0) == date(2026, 1, 2)
    with pytest.raises(ValueError):
        add_business_days(date(2026, 1, 2), -1)
