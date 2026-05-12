"""RFC-0001 §6.4: filesystem CAS round-trips and dedups."""

from pathlib import Path

import pytest

from replayd.cas import FilesystemCas
from replayd.cid import HashAlgorithm


@pytest.fixture
def cas(tmp_path: Path) -> FilesystemCas:
    return FilesystemCas(tmp_path)


def test_put_get_round_trip(cas: FilesystemCas) -> None:
    value = {"hello": "world", "n": 42, "lst": [1, 2, 3]}
    cid = cas.put(value)
    assert cas.has(cid)
    assert cas.get(cid) == value


def test_put_is_idempotent(cas: FilesystemCas) -> None:
    value = {"x": 1}
    cid1 = cas.put(value)
    cid2 = cas.put(value)
    assert cid1 == cid2


def test_path_layout(cas: FilesystemCas) -> None:
    cid = cas.put({"hi": "there"})
    path = cas._path_for(cid)
    # path must end with the full hex digest
    assert path.name == cid.digest.hex()
    # and live under /<root>/cas/blake3-256/<aa>/<bb>/
    parts = path.relative_to(cas.root).parts
    assert parts[0] == "cas"
    assert parts[1] == "blake3-256"
    assert parts[2] == cid.digest.hex()[:2]
    assert parts[3] == cid.digest.hex()[2:4]


def test_rejects_wrong_algorithm(tmp_path: Path) -> None:
    blake3 = FilesystemCas(tmp_path, HashAlgorithm.BLAKE3_256)
    cid_blake3 = blake3.put({"x": 1})
    sha = FilesystemCas(tmp_path, HashAlgorithm.SHA_256)
    with pytest.raises(ValueError):
        sha.has(cid_blake3)
