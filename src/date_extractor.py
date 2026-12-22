"""Extração e validação de datas via nome de arquivo e metadados (exiftool)."""

import json
import logging
import re
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Iterable

from src.config import (
    EXIFTOOL_BATCH_SIZE,
    MIN_VALID_YEAR,
    SUBPROCESS_TIMEOUT_SECONDS,
)
from src.models import DatePrecision, DateRule, ExtractedDate

logger = logging.getLogger(__name__)

# Ordem de prioridade das tags de metadados
METADATA_DATE_TAGS: tuple[str, ...] = (
    "DateTimeOriginal",
    "CreateDate",
    "MediaCreateDate",
    "TrackCreateDate",
    "ModifyDate",
)

# 1. Data e hora completas:
#    Exemplos: VID_20210715_143022, PXL_20220304_180512345,
#              2021-07-15_14-30-22, 2021-07-15 14.30.22, Screenshot_20230510-142311,
#              WhatsApp Image 2023-06-02 at 22.13.38, Imagem do WhatsApp de 2023-06-02 à(s) 22.13.38,
#              WhatsApp Image 2023-06-02 at 9.13.38 PM
_RE_FULL_DATETIME = re.compile(
    r"(?<!\d)"
    r"(?P<year>(?:199\d|20\d{2}))[-_.]?"
    r"(?P<month>0[1-9]|1[0-2])[-_.]?"
    r"(?P<day>0[1-9]|[12]\d|3[01])"
    r"(?:[\s_\-T.]+|[\s_\-]+(?:at|às|as|à\(s\)|a\(s\))[\s_\-]+)"
    r"(?:"
    r"(?P<h_sep>[01]?\d|2[0-3])[-_.:](?P<m_sep>[0-5]\d)[-_.:](?P<s_sep>[0-5]\d)"
    r"|(?P<h_cmp>[01]\d|2[0-3])(?P<m_cmp>[0-5]\d)(?P<s_cmp>[0-5]\d)(?:\d{1,3})?"
    r")"
    r"(?:\s*(?P<ampm>[AP]M)(?![A-Za-z]))?"
    r"(?!\d)",
    re.IGNORECASE,
)

# 2. Data com separadores: YYYY-MM-DD, YYYY_MM_DD, YYYY.MM.DD
_RE_DATE_SEPARATED = re.compile(
    r"(?<!\d)"
    r"((?:199\d|20\d{2}))([-_.])"
    r"(0[1-9]|1[0-2])\2"
    r"(0[1-9]|[12]\d|3[01])"
    r"(?!\d)"
)

# 3. Data compacta YYYYMMDD (ex.: IMG-20200415-WA0001, 20200415_foto, IMG20200415)
_RE_DATE_COMPACT = re.compile(
    r"(?<!\d)"
    r"((?:199\d|20\d{2}))"
    r"(0[1-9]|1[0-2])"
    r"(0[1-9]|[12]\d|3[01])"
    r"(?!\d)"
)

# 4. Ano isolado de 4 dígitos (ex.: natal_2018_familia, 2005)
_RE_YEAR_ONLY = re.compile(r"(?<!\d)((?:199\d|20\d{2}))(?!\d)")

# Parsing de datas retornadas pelo exiftool (ex.: 2021:07:15 14:30:22-03:00)
_RE_EXIF_DATETIME = re.compile(
    r"^\s*(\d{4})[:\-](\d{2})[:\-](\d{2})(?:[T\s](\d{2}):(\d{2}):(\d{2}))?"
)


def is_valid_date(dt: datetime, now: datetime | None = None) -> bool:
    """Valida se a data está entre MIN_VALID_YEAR (1990) e o momento atual."""
    reference = now or datetime.now()
    if dt.year < MIN_VALID_YEAR or dt.year > reference.year:
        return False
    return dt <= reference


def _safe_datetime(
    year: int,
    month: int,
    day: int,
    hour: int = 0,
    minute: int = 0,
    second: int = 0,
    now: datetime | None = None,
) -> datetime | None:
    try:
        dt = datetime(year, month, day, hour, minute, second)
    except ValueError:
        return None
    if not is_valid_date(dt, now=now):
        return None
    return dt


def extract_date_from_filename(
    file_path: Path,
    now: datetime | None = None,
) -> ExtractedDate | None:
    """Extrai uma data válida do nome do arquivo usando regex abrangente."""
    stem = file_path.stem

    for match in _RE_FULL_DATETIME.finditer(stem):
        year = int(match.group("year"))
        month = int(match.group("month"))
        day = int(match.group("day"))
        if match.group("h_sep") is not None:
            hour = int(match.group("h_sep"))
            minute = int(match.group("m_sep"))
            second = int(match.group("s_sep"))
        else:
            hour = int(match.group("h_cmp"))
            minute = int(match.group("m_cmp"))
            second = int(match.group("s_cmp"))

        ampm = match.group("ampm")
        if ampm is not None:
            if hour == 0 or hour > 12:
                continue
            ampm_upper = ampm.upper()
            if ampm_upper == "PM" and hour < 12:
                hour += 12
            elif ampm_upper == "AM" and hour == 12:
                hour = 0

        dt = _safe_datetime(year, month, day, hour, minute, second, now=now)
        if dt is not None:
            return ExtractedDate(
                dt=dt,
                precision=DatePrecision.FULL_DATETIME,
                source_detail="regex:full_datetime",
            )

    for match in _RE_DATE_SEPARATED.finditer(stem):
        year, _, month, day = match.groups()
        dt = _safe_datetime(int(year), int(month), int(day), now=now)
        if dt is not None:
            return ExtractedDate(
                dt=dt,
                precision=DatePrecision.DATE_ONLY,
                source_detail="regex:date_separated",
            )

    for match in _RE_DATE_COMPACT.finditer(stem):
        year, month, day = (int(g) for g in match.groups())
        dt = _safe_datetime(year, month, day, now=now)
        if dt is not None:
            return ExtractedDate(
                dt=dt,
                precision=DatePrecision.DATE_ONLY,
                source_detail="regex:date_compact",
            )

    for match in _RE_YEAR_ONLY.finditer(stem):
        year = int(match.group(1))
        dt = _safe_datetime(year, 1, 1, now=now)
        if dt is not None:
            return ExtractedDate(
                dt=dt,
                precision=DatePrecision.YEAR_ONLY,
                source_detail="regex:year_only",
            )

    return None


def parse_exif_date(raw_value: object, now: datetime | None = None) -> ExtractedDate | None:
    """Converte uma string de data do exiftool em ExtractedDate válido."""
    if raw_value is None:
        return None
    text = str(raw_value).strip()
    if not text or text.startswith("0000"):
        return None

    match = _RE_EXIF_DATETIME.match(text)
    if not match:
        return None

    year = int(match.group(1))
    month = int(match.group(2))
    day = int(match.group(3))
    if match.group(4) is not None:
        hour = int(match.group(4))
        minute = int(match.group(5))
        second = int(match.group(6))
        precision = DatePrecision.FULL_DATETIME
    else:
        hour = minute = second = 0
        precision = DatePrecision.DATE_ONLY

    dt = _safe_datetime(year, month, day, hour, minute, second, now=now)
    if dt is None:
        return None
    return ExtractedDate(dt=dt, precision=precision, source_detail="exiftool")


def _extract_best_date_from_exif_entry(
    entry: dict,
    now: datetime | None = None,
) -> ExtractedDate | None:
    for tag in METADATA_DATE_TAGS:
        raw_val = entry.get(tag)
        parsed = parse_exif_date(raw_val, now=now)
        if parsed is not None:
            return ExtractedDate(
                dt=parsed.dt,
                precision=parsed.precision,
                source_detail=f"exiftool:{tag}",
            )
    return None


def _run_exiftool_read(paths: list[Path]) -> list[dict] | None:
    cmd = [
        "exiftool",
        "-j",
        "-n",
        "-s",
        "-charset",
        "filename=utf8",
        "-DateTimeOriginal",
        "-CreateDate",
        "-MediaCreateDate",
        "-TrackCreateDate",
        "-ModifyDate",
        *[str(p) for p in paths],
    ]
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=SUBPROCESS_TIMEOUT_SECONDS,
            check=False,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        logger.warning("Falha ao executar exiftool para leitura: %s", exc)
        return None

    if not result.stdout.strip():
        return None

    try:
        data = json.loads(result.stdout)
        return data if isinstance(data, list) else None
    except json.JSONDecodeError as exc:
        logger.warning("Saída JSON inválida do exiftool: %s", exc)
        return None


def extract_date_from_metadata(
    file_path: Path,
    now: datetime | None = None,
) -> ExtractedDate | None:
    """Extrai a melhor data válida dos metadados de um único arquivo via exiftool."""
    entries = _run_exiftool_read([file_path])
    if not entries:
        return None
    return _extract_best_date_from_exif_entry(entries[0], now=now)


def extract_metadata_dates_batch(
    file_paths: Iterable[Path],
    batch_size: int = EXIFTOOL_BATCH_SIZE,
    now: datetime | None = None,
) -> dict[Path, ExtractedDate | None]:
    """Extrai datas de metadados em lotes para alto desempenho em grandes backups."""
    paths_list = list(file_paths)
    results: dict[Path, ExtractedDate | None] = {p: None for p in paths_list}

    for start in range(0, len(paths_list), batch_size):
        chunk = paths_list[start : start + batch_size]
        entries = _run_exiftool_read(chunk)
        if entries is None or len(entries) != len(chunk):
            # Fallback individual para não perder metadados de arquivos saudáveis no lote
            for path in chunk:
                results[path] = extract_date_from_metadata(path, now=now)
            continue

        by_source = {
            Path(entry["SourceFile"]).resolve(): entry
            for entry in entries
            if "SourceFile" in entry
        }
        for path in chunk:
            entry = by_source.get(path.resolve())
            if entry is not None:
                results[path] = _extract_best_date_from_exif_entry(entry, now=now)

    return results


def extract_oldest_filesystem_date(
    file_path: Path,
    now: datetime | None = None,
) -> ExtractedDate | None:
    """Retorna a data válida mais antiga entre criado, modificado e acessado do arquivo."""
    try:
        stat = file_path.stat()
    except OSError as exc:
        logger.warning("Não foi possível ler timestamps do sistema de arquivos (%s): %s", file_path, exc)
        return None

    raw_timestamps: list[float] = []
    birthtime = getattr(stat, "st_birthtime", None)
    if birthtime is not None:
        raw_timestamps.append(birthtime)
    raw_timestamps.extend([stat.st_mtime, stat.st_ctime, stat.st_atime])

    valid_dates: list[datetime] = []
    for ts in raw_timestamps:
        try:
            dt = datetime.fromtimestamp(ts).replace(microsecond=0)
        except (OSError, OverflowError, ValueError):
            continue
        if is_valid_date(dt, now=now):
            valid_dates.append(dt)

    if not valid_dates:
        return None

    return ExtractedDate(
        dt=min(valid_dates),
        precision=DatePrecision.FULL_DATETIME,
        source_detail="filesystem:oldest",
    )


def choose_date(
    filename_date: ExtractedDate | None,
    metadata_date: ExtractedDate | None,
) -> tuple[ExtractedDate | None, DateRule]:
    """Aplica a regra oficial de desempate entre data do nome e data de metadados."""
    if filename_date is None and metadata_date is None:
        return None, DateRule.NENHUMA

    if filename_date is not None and metadata_date is None:
        return filename_date, DateRule.APENAS_NOME

    if filename_date is None and metadata_date is not None:
        return metadata_date, DateRule.APENAS_METADATA

    assert filename_date is not None and metadata_date is not None
    if metadata_date.dt < filename_date.dt:
        return metadata_date, DateRule.METADATA_MAIS_ANTIGO

    return filename_date, DateRule.NOME_ARQUIVO
