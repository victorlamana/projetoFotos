"""Cálculo de hash SHA-256 em streaming para suportar vídeos grandes."""

import hashlib
from pathlib import Path

from src.config import HASH_CHUNK_SIZE


def compute_sha256(file_path: Path, chunk_size: int = HASH_CHUNK_SIZE) -> str:
    """Calcula o SHA-256 hexadecimal de um arquivo lendo em blocos."""
    hasher = hashlib.sha256()
    with file_path.open("rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()
