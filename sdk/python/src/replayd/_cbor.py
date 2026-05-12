"""Canonical CBOR encoding (RFC 8949 §4.2.1 Deterministic Encoding).

Replayd uses CBOR-canonical as the pre-hash form for all content-addressed
payloads. Two semantically equal payloads MUST produce byte-identical CBOR
and therefore byte-identical CIDs. See RFC-0001 §6.2.
"""

from __future__ import annotations

from typing import Any

import cbor2

__all__ = ["decode", "encode_canonical"]


def encode_canonical(value: Any) -> bytes:
    """Encode a value as deterministic CBOR.

    cbor2's ``canonical=True`` flag enables RFC 8949 §4.2.1 deterministic
    encoding: shortest forms, sorted map keys (by encoded-bytes order),
    no indefinite-length items, and float minification.
    """
    return cbor2.dumps(value, canonical=True, datetime_as_timestamp=True)


def decode(data: bytes) -> Any:
    """Decode CBOR bytes back to Python values.

    Decoding does not require canonical encoding; this is for round-trip
    convenience and inspection only.
    """
    return cbor2.loads(data)
