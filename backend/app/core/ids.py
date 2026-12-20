import os
import time
import uuid


def uuid7() -> uuid.UUID:
    """UUID version 7 (RFC 9562): 48-bit Unix ms timestamp + random bits, so ids sort by time.

    shortcut: hand-rolled because Python 3.12 has no uuid.uuid7 (added in 3.14); swap for the
    stdlib when the project moves to 3.14.
    """
    ms = time.time_ns() // 1_000_000
    rand = int.from_bytes(os.urandom(10), "big")  # 80 random bits; 74 are used
    value = (ms & ((1 << 48) - 1)) << 80
    value |= 0x7 << 76  # version
    value |= ((rand >> 62) & 0xFFF) << 64  # rand_a (12 bits)
    value |= 0b10 << 62  # RFC 4122 variant
    value |= rand & ((1 << 62) - 1)  # rand_b (62 bits)
    return uuid.UUID(int=value)
