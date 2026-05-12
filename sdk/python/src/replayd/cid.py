"""Content identifiers (CIDs) — RFC-0001 §6.3.

A CID is a length-prefixed byte string:
    algorithm_code:uint8 || digest_length:uint8 || digest:bytes

For BLAKE3-256 (the default) and SHA-256, this yields a 34-byte CID.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from enum import IntEnum
from typing import Any

import blake3

from ._cbor import encode_canonical

__all__ = ["Cid", "HashAlgorithm", "compute_cid"]


class HashAlgorithm(IntEnum):
    """Registered hash algorithms. See RFC-0001 §6.1."""

    BLAKE3_256 = 0x01
    SHA_256 = 0x02


@dataclass(frozen=True, slots=True)
class Cid:
    """A content identifier: algorithm + digest."""

    algorithm: HashAlgorithm
    digest: bytes

    def __post_init__(self) -> None:
        expected_len = 32  # both BLAKE3-256 and SHA-256
        if len(self.digest) != expected_len:
            raise ValueError(
                f"digest length {len(self.digest)} != expected {expected_len} "
                f"for {self.algorithm.name}"
            )

    def to_bytes(self) -> bytes:
        return bytes([int(self.algorithm), len(self.digest)]) + self.digest

    @classmethod
    def from_bytes(cls, data: bytes) -> Cid:
        if len(data) < 2:
            raise ValueError("CID too short")
        algo = HashAlgorithm(data[0])
        digest_len = data[1]
        if len(data) != 2 + digest_len:
            raise ValueError(
                f"CID length mismatch: header says {digest_len} digest bytes, got {len(data) - 2}"
            )
        return cls(algorithm=algo, digest=data[2:])

    def hex(self) -> str:
        return self.to_bytes().hex()

    @classmethod
    def from_hex(cls, hex_str: str) -> Cid:
        return cls.from_bytes(bytes.fromhex(hex_str))

    def __repr__(self) -> str:
        return f"Cid({self.algorithm.name}:{self.digest[:8].hex()}...)"


def _hash(data: bytes, algorithm: HashAlgorithm) -> bytes:
    if algorithm == HashAlgorithm.BLAKE3_256:
        return blake3.blake3(data).digest()
    if algorithm == HashAlgorithm.SHA_256:
        return hashlib.sha256(data).digest()
    raise ValueError(f"unsupported hash algorithm: {algorithm}")


def compute_cid(value: Any, algorithm: HashAlgorithm = HashAlgorithm.BLAKE3_256) -> Cid:
    """Compute the CID of a value.

    The value is first encoded with canonical CBOR (RFC 8949 §4.2.1),
    then hashed. Two semantically-equal Python values produce byte-identical
    CIDs. See RFC-0001 §6.5.
    """
    return compute_cid_from_bytes(encode_canonical(value), algorithm)


def compute_cid_from_bytes(
    data: bytes,
    algorithm: HashAlgorithm = HashAlgorithm.BLAKE3_256,
) -> Cid:
    """Compute the CID of pre-encoded bytes. Caller is responsible for canonicalization."""
    return Cid(algorithm=algorithm, digest=_hash(data, algorithm))
