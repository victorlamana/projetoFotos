"""Padronização de metadados (exiftool) e mtime (os.utime) na cópia de destino."""

import logging
import os
import subprocess
from pathlib import Path

from src.config import SUBPROCESS_TIMEOUT_SECONDS
from src.models import ExtractedDate, MediaType

logger = logging.getLogger(__name__)


def apply_metadata_and_mtime(
    dest_path: Path,
    media_type: MediaType,
    chosen_date: ExtractedDate,
) -> str | None:
    """Grava a data escolhida nos metadados e sincroniza o mtime da cópia.

    Retorna uma mensagem de aviso caso ocorra erro em formato não suportado,
    sem nunca interromper ou invalidar a cópia do arquivo.
    """
    warnings: list[str] = []
    exif_str = chosen_date.format_for_exif()

    if media_type == MediaType.PHOTO:
        tag_args = [
            f"-DateTimeOriginal={exif_str}",
            f"-CreateDate={exif_str}",
            f"-ModifyDate={exif_str}",
        ]
    else:
        tag_args = [
            f"-CreateDate={exif_str}",
            f"-MediaCreateDate={exif_str}",
            f"-TrackCreateDate={exif_str}",
            f"-ModifyDate={exif_str}",
        ]

    cmd = [
        "exiftool",
        "-overwrite_original",
        "-charset",
        "filename=utf8",
        *tag_args,
        str(dest_path),
    ]

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=SUBPROCESS_TIMEOUT_SECONDS,
            check=False,
        )
        if result.returncode != 0:
            stderr_lines = (result.stderr or "").strip().splitlines()
            detail = stderr_lines[0] if stderr_lines else f"exit code {result.returncode}"
            msg = f"Aviso ao gravar metadados via exiftool: {detail}"
            logger.warning("%s (%s)", msg, dest_path)
            warnings.append(msg)
    except subprocess.TimeoutExpired:
        msg = "Aviso: timeout ao gravar metadados via exiftool"
        logger.warning("%s (%s)", msg, dest_path)
        warnings.append(msg)
    except OSError as exc:
        msg = f"Aviso ao invocar exiftool: {exc}"
        logger.warning("%s (%s)", msg, dest_path)
        warnings.append(msg)

    try:
        timestamp = chosen_date.dt.timestamp()
        os.utime(dest_path, (timestamp, timestamp))
    except (OSError, OverflowError, ValueError) as exc:
        msg = f"Aviso ao sincronizar mtime (os.utime): {exc}"
        logger.warning("%s (%s)", msg, dest_path)
        warnings.append(msg)

    return "; ".join(warnings) if warnings else None
