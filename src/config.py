"""Configurações globais e constantes do organizador de mídia."""

from dataclasses import dataclass
from pathlib import Path

PHOTO_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".jpg",
        ".jpeg",
        ".png",
        ".heic",
        ".heif",
        ".webp",
        ".gif",
        ".bmp",
        ".tiff",
    }
)

VIDEO_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".mp4",
        ".mov",
        ".avi",
        ".mkv",
        ".3gp",
        ".m4v",
    }
)

MEDIA_EXTENSIONS: frozenset[str] = PHOTO_EXTENSIONS | VIDEO_EXTENSIONS

MIN_VALID_YEAR: int = 1990
HASH_CHUNK_SIZE: int = 1024 * 1024  # 1 MiB
EXIFTOOL_BATCH_SIZE: int = 100
SUBPROCESS_TIMEOUT_SECONDS: int = 60
DEFAULT_WORKERS: int = 4

DIR_CORROMPIDOS: str = "Corrompidos"
DIR_DUPLICATAS: str = "Duplicatas"
DIR_SEM_DATA: str = "Sem_Data"
REPORT_FILENAME: str = "relatorio_execucao.csv"
DEFAULT_RULES_FILENAME: str = "/app/regras_pastas.csv"


@dataclass(frozen=True)
class AppConfig:
    """Parâmetros de execução do organizador."""

    input_dir: Path
    output_dir: Path
    dry_run: bool = True
    log_level: str = "INFO"
    workers: int = DEFAULT_WORKERS
    rules_file: Path | None = None
