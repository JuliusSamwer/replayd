"""Content-addressed storage (CAS).

Implements the local-filesystem CAS layout from RFC-0001 §6.4:

    <root>/cas/<algo>/<aa>/<bb>/<full-cid-hex>

Other backends (S3, GCS) are planned for RFC-0003.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol

from ._cbor import decode, encode_canonical
from .cid import Cid, HashAlgorithm, compute_cid_from_bytes

__all__ = ["CasStore", "FilesystemCas"]


class CasStore(Protocol):
    """Content-addressed blob store."""

    def put(self, value: Any) -> Cid: ...
    def put_bytes(self, data: bytes) -> Cid: ...
    def get(self, cid: Cid) -> Any: ...
    def get_bytes(self, cid: Cid) -> bytes: ...
    def has(self, cid: Cid) -> bool: ...


class FilesystemCas:
    """Local-filesystem CAS implementation.

    Blobs are stored as raw CBOR bytes at:
        <root>/cas/<algo>/<aa>/<bb>/<full-cid-hex>
    """

    def __init__(self, root: Path, algorithm: HashAlgorithm = HashAlgorithm.BLAKE3_256):
        self.root = Path(root)
        self.algorithm = algorithm
        self._base = self.root / "cas" / self._algo_dir(algorithm)
        self._base.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _algo_dir(algorithm: HashAlgorithm) -> str:
        return {
            HashAlgorithm.BLAKE3_256: "blake3-256",
            HashAlgorithm.SHA_256: "sha-256",
        }[algorithm]

    def _path_for(self, cid: Cid) -> Path:
        if cid.algorithm != self.algorithm:
            raise ValueError(
                f"CID algorithm {cid.algorithm.name} does not match "
                f"store algorithm {self.algorithm.name}"
            )
        hex_digest = cid.digest.hex()
        return self._base / hex_digest[:2] / hex_digest[2:4] / hex_digest

    def put(self, value: Any) -> Cid:
        """Encode and store a Python value. Returns its CID."""
        return self.put_bytes(encode_canonical(value))

    def put_bytes(self, data: bytes) -> Cid:
        """Store pre-encoded bytes. Caller is responsible for canonicalization."""
        cid = compute_cid_from_bytes(data, self.algorithm)
        path = self._path_for(cid)
        if path.exists():
            # CAS dedup: already stored.
            return cid
        path.parent.mkdir(parents=True, exist_ok=True)
        # Atomic write: write to a temp file in the same directory, then rename.
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(data)
        tmp.rename(path)
        return cid

    def get(self, cid: Cid) -> Any:
        return decode(self.get_bytes(cid))

    def get_bytes(self, cid: Cid) -> bytes:
        return self._path_for(cid).read_bytes()

    def has(self, cid: Cid) -> bool:
        return self._path_for(cid).exists()
