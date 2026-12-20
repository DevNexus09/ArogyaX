from datetime import date

import pytest

from app.modules.profiles.schemas import age_years, bmi, normalize_bd_phone


@pytest.mark.parametrize(
    ("dob", "today", "age"),
    [
        (date(1990, 6, 15), date(2026, 6, 15), 36),  # birthday today
        (date(1990, 6, 15), date(2026, 6, 14), 35),  # day before
        (date(1990, 6, 15), date(2026, 6, 16), 36),
        (date(2000, 2, 29), date(2026, 2, 28), 25),  # leap-day birthday, non-leap year...
        (date(2000, 2, 29), date(2026, 3, 1), 26),  # ...counts from 1 March
        (date(2000, 2, 29), date(2028, 2, 29), 28),  # leap year: on the day
        (date(2026, 1, 1), date(2026, 1, 1), 0),
    ],
)
def test_age_years(dob: date, today: date, age: int) -> None:
    assert age_years(dob, today) == age


def test_age_years_without_dob_is_none() -> None:
    assert age_years(None, date(2026, 1, 1)) is None


@pytest.mark.parametrize(
    ("height", "weight", "expected"),
    [
        (170, 65, 22.5),  # 22.49 -> 22.5
        (160, 80, 31.3),  # 31.25 -> 31.3 (half up, not banker's)
        (150.5, 50.2, 22.2),
        (None, 60, None),
        (170, None, None),
    ],
)
def test_bmi(height: float | None, weight: float | None, expected: float | None) -> None:
    assert bmi(height, weight) == expected


@pytest.mark.parametrize(
    ("raw", "normalized"),
    [
        ("+8801712345678", "+8801712345678"),
        ("01712345678", "+8801712345678"),
        ("8801912345678", "+8801912345678"),
        ("+880 1712-345 678", "+8801712345678"),
    ],
)
def test_bd_phone_normalizes(raw: str, normalized: str) -> None:
    assert normalize_bd_phone(raw) == normalized


@pytest.mark.parametrize(
    "bad",
    ["+8801212345678", "+880171234567", "+88017123456789", "+14155550123", "0171234567x", ""],
)
def test_bd_phone_rejects(bad: str) -> None:
    with pytest.raises(ValueError, match="Bangladesh mobile"):
        normalize_bd_phone(bad)
