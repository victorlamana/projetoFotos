"""Padronização de nomes de arquivos e resolução segura de colisões."""

import re
import unicodedata
from pathlib import Path

from src.config import DIR_DUPLICATAS
from src.models import DatePrecision, ExtractedDate

_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


def sanitize_filename(name: str, max_len: int = 60) -> str:
    """Normaliza nome de arquivo para ASCII minúsculo seguro para Windows/Linux."""
    normalized = unicodedata.normalize("NFKD", name)
    ascii_only = normalized.encode("ascii", "ignore").decode("ascii").lower()
    cleaned = _NON_ALNUM_RE.sub("_", ascii_only).strip("_")
    if not cleaned:
        cleaned = "arquivo"
    return cleaned[:max_len].rstrip("_") or "arquivo"


def build_organized_filename(
    original_path: Path,
    chosen_date: ExtractedDate,
    sha256: str,
) -> str:
    """Gera o nome padronizado conforme a precisão da data escolhida."""
    short_hash = sha256[:6].lower()
    ext = original_path.suffix.lower()

    if chosen_date.precision == DatePrecision.YEAR_ONLY:
        sanitized = sanitize_filename(original_path.stem)
        return f"{chosen_date.dt.year:04d}-00-00_{sanitized}_{short_hash}{ext}"

    return f"{chosen_date.dt.strftime('%Y-%m-%d_%H-%M-%S')}_{short_hash}{ext}"


def resolve_collision(dest_path: Path, reserved: set[Path]) -> Path:
    """Garante caminho único sem sobrescrever arquivos existentes ou reservados."""
    candidate = dest_path
    counter = 1
    while candidate in reserved or candidate.exists():
        candidate = dest_path.with_name(f"{dest_path.stem}_{counter}{dest_path.suffix}")
        counter += 1
    reserved.add(candidate)
    return candidate


def build_duplicate_path(
    output_dir: Path,
    original_path: Path,
    dup_index: int,
    reserved: set[Path],
) -> Path:
    """Gera o destino em Duplicatas/ com sufixo _dupN sem risco de sobrescrita."""
    ext = original_path.suffix.lower()
    base = output_dir / DIR_DUPLICATAS / f"{original_path.stem}_dup{dup_index}{ext}"
    return resolve_collision(base, reserved)
