"""RFC-0001 §6: CIDs are deterministic, length-correct, and round-trippable."""

import pytest

from replayd.cid import Cid, HashAlgorithm, compute_cid


def test_cid_is_deterministic() -> None:
    a = compute_cid({"k": "v", "n": 1})
    b = compute_cid({"n": 1, "k": "v"})  # different map order, same value
    assert a == b


def test_cid_byte_format() -> None:
    cid = compute_cid({"hello": "world"})
    raw = cid.to_bytes()
    # algorithm code byte + digest length byte + 32 digest bytes = 34
    assert len(raw) == 34
    assert raw[0] == HashAlgorithm.BLAKE3_256
    assert raw[1] == 32


def test_cid_round_trip_bytes() -> None:
    cid = compute_cid({"x": 1})
    assert Cid.from_bytes(cid.to_bytes()) == cid


def test_cid_round_trip_hex() -> None:
    cid = compute_cid({"x": 1})
    assert Cid.from_hex(cid.hex()) == cid


def test_cid_rejects_wrong_digest_length() -> None:
    with pytest.raises(ValueError):
        Cid(algorithm=HashAlgorithm.BLAKE3_256, digest=b"\x00" * 16)


def test_blake3_and_sha256_differ() -> None:
    blake3_cid = compute_cid("hello", HashAlgorithm.BLAKE3_256)
    sha256_cid = compute_cid("hello", HashAlgorithm.SHA_256)
    assert blake3_cid != sha256_cid
    assert blake3_cid.digest != sha256_cid.digest
