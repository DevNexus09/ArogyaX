from functools import cache
from pathlib import Path

MIN_LENGTH = 10
_COMMON_FILE = Path(__file__).with_name("common_passwords.txt")


@cache
def _common() -> frozenset[str]:
    lines = _COMMON_FILE.read_text(encoding="utf-8").splitlines()
    return frozenset(line for line in lines if line and not line.startswith("#"))


def password_problem(password: str, email: str) -> str | None:
    """Why the password is not allowed, or None when it is fine."""
    if len(password) < MIN_LENGTH:
        return f"Password must be at least {MIN_LENGTH} characters"
    if password.casefold() in _common():
        return "Password is too common"
    if password.casefold() == email.casefold():
        return "Password must not be your email address"
    return None
