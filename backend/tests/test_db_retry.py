import pytest

from app.core.db import connect_with_retry


class FlakySession:
    def __init__(self, failures: int) -> None:
        self.failures = failures
        self.calls = 0

    async def connection(self) -> object:
        self.calls += 1
        if self.calls <= self.failures:
            raise ConnectionRefusedError("neon is waking up")
        return object()


async def _no_sleep(_: float) -> None:
    return None


async def test_retries_until_connected() -> None:
    s = FlakySession(failures=2)
    await connect_with_retry(s, tries=3, sleep=_no_sleep)  # type: ignore[arg-type]
    assert s.calls == 3


async def test_gives_up_after_three_tries() -> None:
    s = FlakySession(failures=5)
    with pytest.raises(ConnectionRefusedError):
        await connect_with_retry(s, tries=3, sleep=_no_sleep)  # type: ignore[arg-type]
    assert s.calls == 3


async def test_backoff_doubles() -> None:
    delays: list[float] = []

    async def record(d: float) -> None:
        delays.append(d)

    await connect_with_retry(FlakySession(failures=2), tries=3, base_delay=0.5, sleep=record)  # type: ignore[arg-type]
    assert delays == [0.5, 1.0]
