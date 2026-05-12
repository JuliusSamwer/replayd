"""UUIDv7 generation (RFC 9562 §5.7).

UUIDv7 is a time-ordered UUID:
  - first 48 bits: Unix milliseconds (big-endian)
  - next 12 bits: random or counter (we use random)
  - next 2 bits: version (0b0111 in high nibble)
  - next 62 bits: random
  - remaining 2 bits in byte 8: variant (0b10)

Python's stdlib uuid module does not yet generate v7 (as of 3.13). This
implementation is small enough to inline rather than take a dependency.
"""

from __future__ import annotations

import os
import time
from uuid import UUID

__all__ = ["uuid7", "uuid7_bytes"]


def uuid7_bytes() -> bytes:
    """Return a UUIDv7 as 16 raw bytes."""
    ms = int(time.time() * 1000) & 0xFFFFFFFFFFFF  # 48 bits
    rand_a = int.from_bytes(os.urandom(2), "big") & 0x0FFF  # 12 bits
    rand_b = int.from_bytes(os.urandom(8), "big") & 0x3FFFFFFFFFFFFFFF  # 62 bits

    # Compose the 128-bit value.
    #  48 bits: ms
    #   4 bits: version (0b0111)
    #  12 bits: rand_a
    #   2 bits: variant (0b10)
    #  62 bits: rand_b
    value = (ms << 80) | (0x7 << 76) | (rand_a << 64) | (0b10 << 62) | rand_b
    return value.to_bytes(16, "big")


def uuid7() -> UUID:
    """Return a UUIDv7 as a uuid.UUID."""
    return UUID(bytes=uuid7_bytes())
