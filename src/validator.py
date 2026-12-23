"""Validação real de integridade de fotos (Pillow/HEIF) e vídeos (ffprobe)."""

import json
import logging
import subprocess
from pathlib import Path

from PIL import Image, ImageFile

from src.config import SUBPROCESS_TIMEOUT_SECONDS
from src.models import MediaType

logger = logging.getLogger(__name__)

# Garante que imagens truncadas falhem na decodificação
ImageFile.LOAD_TRUNCATED_IMAGES = False

# Permite panoramas/fotosferas grandes (até 300 MP) comuns no Google Photos
# sem abrir mão da proteção contra decompression bombs extremos
Image.MAX_IMAGE_PIXELS = 300_000_000

try:
    from pillow_heif import register_heif_opener

    register_heif_opener()
except Exception as exc:  # pragma: no cover
    logger.warning("pillow-heif indisponível; arquivos HEIC/HEIF podem falhar: %s", exc)


def validate_photo(file_path: Path) -> tuple[bool, str]:
    """Valida a integridade real de uma imagem usando Pillow."""
    try:
        with Image.open(file_path) as img:
            img.verify()
        with Image.open(file_path) as img:
            img.load()
        return True, ""
    except Exception as exc:
        return False, f"Imagem inválida/corrompida: {exc}"


def validate_video(file_path: Path) -> tuple[bool, str]:
    """Valida a estrutura e os streams de um vídeo usando ffprobe."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration:stream=codec_type",
        "-of",
        "json",
        str(file_path),
    ]
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=SUBPROCESS_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return False, "Timeout ao validar vídeo com ffprobe"
    except OSError as exc:
        return False, f"Erro ao executar ffprobe: {exc}"

    if result.returncode != 0:
        err = (result.stderr or "").strip().splitlines()
        detail = err[0] if err else f"código de saída {result.returncode}"
        return False, f"Vídeo inválido/corrompido (ffprobe): {detail}"

    try:
        payload = json.loads(result.stdout or "{}")
    except json.JSONDecodeError as exc:
        return False, f"Saída JSON inválida do ffprobe: {exc}"

    streams = payload.get("streams") or []
    if not streams:
        return False, "Vídeo sem streams válidos detectados pelo ffprobe"

    codec_types = {s.get("codec_type") for s in streams}
    if "video" not in codec_types:
        return False, "Arquivo de vídeo sem stream de vídeo válido"

    return True, ""


def validate_media_file(file_path: Path, media_type: MediaType) -> tuple[bool, str]:
    """Valida existência, tamanho > 0 e integridade do arquivo de mídia."""
    try:
        stat = file_path.stat()
    except OSError as exc:
        return False, f"Não foi possível ler o arquivo: {exc}"

    if stat.st_size <= 0:
        return False, "Arquivo vazio (0 bytes)"

    if media_type == MediaType.PHOTO:
        return validate_photo(file_path)
    return validate_video(file_path)
