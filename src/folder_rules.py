"""Leitura e aplicação da planilha de regras por pasta (regras_pastas.csv)."""

import csv
import logging
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from src.date_extractor import is_valid_date
from src.models import DatePrecision, DateRule, ExtractedDate

logger = logging.getLogger(__name__)

# Padrões de data/ano em nomes de pastas:
# 1. YYYY-MM-DD / YYYY_MM_DD / YYYY.MM.DD
_RE_DIR_YMD = re.compile(
    r"(?<!\d)((?:199\d|20\d{2}))[-_.](0[1-9]|1[0-2])[-_.](0[1-9]|[12]\d|3[01])(?!\d)"
)
# 2. DD.MM.YYYY / DD-MM-YYYY / DD_MM_YYYY
_RE_DIR_DMY4 = re.compile(
    r"(?<!\d)(0[1-9]|[12]\d|3[01])[-_.](0[1-9]|1[0-2])[-_.]((?:199\d|20\d{2}))(?!\d)"
)
# 3. DD.MM.YY / DD-MM-YY / DD_MM_YY (ex.: "14.12.17 foto" -> 2017-12-14)
_RE_DIR_DMY2 = re.compile(
    r"(?<!\d)(0[1-9]|[12]\d|3[01])([-_.])(0[1-9]|1[0-2])\2(\d{2})(?!\d)"
)
# 4. Ano isolado de 4 dígitos (ex.: "Dinarte 2012")
_RE_DIR_YEAR4 = re.compile(r"(?<!\d)((?:199\d|20\d{2}))(?!\d)")


def _normalize_text(value: str) -> str:
    nfkd = unicodedata.normalize("NFKD", value)
    return nfkd.encode("ascii", "ignore").decode("ascii").lower().strip()


def _parse_bool_pt(value: str | None, default: bool = False) -> bool:
    if value is None or not value.strip():
        return default
    return _normalize_text(value) in {"sim", "s", "true", "1", "yes", "y", "on"}


@dataclass(frozen=True)
class FolderRule:
    """Uma linha da planilha regras_pastas.csv."""

    ativo: bool
    tipo_regra: str  # CONTER_TEXTO ou ANO_NA_PASTA
    padrao_pasta: str
    ano_destino: int | None
    alterar_metadata: bool
    observacao: str = ""


@dataclass(frozen=True)
class FolderRuleMatch:
    """Resultado quando um arquivo casa com uma regra de pasta."""

    extracted_date: ExtractedDate
    date_rule: DateRule
    alterar_metadata: bool
    description: str


@dataclass(frozen=True)
class FolderRuleSet:
    """Conjunto de regras carregado da planilha."""

    text_rules: tuple[FolderRule, ...] = ()
    year_in_folder_enabled: bool = True
    year_in_folder_alter_metadata: bool = False


def load_folder_rules(rules_path: Path | None) -> FolderRuleSet:
    """Carrega regras de `regras_pastas.csv` (suporta separador `,` ou `;` do Excel PT-BR)."""
    if rules_path is None or not rules_path.exists():
        logger.info("Planilha de regras de pasta não encontrada (%s); usando detecção padrão de ano na pasta.", rules_path)
        return FolderRuleSet(year_in_folder_enabled=True, year_in_folder_alter_metadata=False)

    raw_text = rules_path.read_text(encoding="utf-8-sig", errors="replace")
    first_line = next((ln for ln in raw_text.splitlines() if ln.strip()), "")
    delimiter = ";" if first_line.count(";") > first_line.count(",") else ","

    text_rules: list[FolderRule] = []
    year_in_folder_enabled = False
    year_in_folder_alter_metadata = False
    saw_year_rule = False

    reader = csv.DictReader(raw_text.splitlines(), delimiter=delimiter)
    for line_no, row in enumerate(reader, start=2):
        # Normaliza nomes de colunas para tolerar espaços ou maiúsculas
        norm_row = {
            _normalize_text(k or ""): (v or "").strip()
            for k, v in row.items()
            if k is not None
        }
        if not any(norm_row.values()):
            continue

        ativo = _parse_bool_pt(norm_row.get("ativo"), default=True)
        tipo = _normalize_text(norm_row.get("tipo_regra", "")).upper()
        padrao = norm_row.get("padrao_pasta", "").strip()
        ano_raw = norm_row.get("ano_destino", "").strip()
        alterar_meta = _parse_bool_pt(norm_row.get("alterar_metadata"), default=False)
        obs = norm_row.get("observacao", "").strip()

        if tipo == "ANO_NA_PASTA":
            saw_year_rule = True
            if ativo:
                year_in_folder_enabled = True
                year_in_folder_alter_metadata = alterar_meta
            continue

        if tipo == "CONTER_TEXTO":
            if not ativo:
                continue
            if not padrao or not ano_raw:
                logger.warning("Regra inválida na linha %d de %s (faltando padrao_pasta ou ano_destino).", line_no, rules_path)
                continue
            try:
                ano_int = int(ano_raw)
            except ValueError:
                logger.warning("Ano inválido '%s' na linha %d de %s.", ano_raw, line_no, rules_path)
                continue
            if not is_valid_date(datetime(ano_int, 1, 1)):
                logger.warning("Ano fora do intervalo válido (%d) na linha %d de %s.", ano_int, line_no, rules_path)
                continue
            text_rules.append(
                FolderRule(
                    ativo=True,
                    tipo_regra="CONTER_TEXTO",
                    padrao_pasta=padrao,
                    ano_destino=ano_int,
                    alterar_metadata=alterar_meta,
                    observacao=obs,
                )
            )
        else:
            logger.warning("Tipo de regra desconhecido '%s' na linha %d de %s.", tipo, line_no, rules_path)

    if not saw_year_rule:
        year_in_folder_enabled = True
        year_in_folder_alter_metadata = False

    logger.info(
        "Regras de pasta carregadas de %s: %d regra(s) específica(s), ANO_NA_PASTA=%s",
        rules_path,
        len(text_rules),
        "ATIVO" if year_in_folder_enabled else "INATIVO",
    )
    return FolderRuleSet(
        text_rules=tuple(text_rules),
        year_in_folder_enabled=year_in_folder_enabled,
        year_in_folder_alter_metadata=year_in_folder_alter_metadata,
    )


def _expand_two_digit_year(yy: int, reference_year: int) -> int:
    if yy >= 90:
        return 1900 + yy
    candidate = 2000 + yy
    if candidate <= reference_year:
        return candidate
    return 1900 + yy


def extract_date_from_folder_name(
    folder_name: str,
    now: datetime | None = None,
) -> ExtractedDate | None:
    """Extrai data ou ano válido do nome de uma única pasta."""
    reference = now or datetime.now()

    for match in _RE_DIR_YMD.finditer(folder_name):
        y, m, d = (int(g) for g in match.groups())
        try:
            dt = datetime(y, m, d)
        except ValueError:
            continue
        if is_valid_date(dt, now=reference):
            return ExtractedDate(dt=dt, precision=DatePrecision.DATE_ONLY, source_detail=f"folder:{folder_name}")

    for match in _RE_DIR_DMY4.finditer(folder_name):
        d, m, y = (int(g) for g in match.groups())
        try:
            dt = datetime(y, m, d)
        except ValueError:
            continue
        if is_valid_date(dt, now=reference):
            return ExtractedDate(dt=dt, precision=DatePrecision.DATE_ONLY, source_detail=f"folder:{folder_name}")

    for match in _RE_DIR_DMY2.finditer(folder_name):
        d_str, _, m_str, yy_str = match.groups()
        y = _expand_two_digit_year(int(yy_str), reference.year)
        try:
            dt = datetime(y, int(m_str), int(d_str))
        except ValueError:
            continue
        if is_valid_date(dt, now=reference):
            return ExtractedDate(dt=dt, precision=DatePrecision.DATE_ONLY, source_detail=f"folder:{folder_name}")

    for match in _RE_DIR_YEAR4.finditer(folder_name):
        y = int(match.group(1))
        dt = datetime(y, 1, 1)
        if is_valid_date(dt, now=reference):
            return ExtractedDate(dt=dt, precision=DatePrecision.YEAR_ONLY, source_detail=f"folder:{folder_name}")

    return None


def _relative_folder_parts(file_path: Path, input_dir: Path) -> tuple[str, ...]:
    """Retorna os nomes das subpastas entre input_dir e o arquivo (do mais raso ao mais profundo)."""
    try:
        rel = file_path.relative_to(input_dir)
    except ValueError:
        rel = file_path
    return rel.parent.parts


def evaluate_folder_rules(
    file_path: Path,
    input_dir: Path,
    current_chosen_date: ExtractedDate | None,
    rule_set: FolderRuleSet,
    now: datetime | None = None,
) -> FolderRuleMatch | None:
    """Avalia regras específicas da planilha e detecção de ano no nome da pasta.

    Prioridade:
    1. Regras específicas (`CONTER_TEXTO`) da planilha — sempre prevalecem quando casam.
    2. Regra `ANO_NA_PASTA` — prevalece quando a pasta tem um ano válido e o arquivo não
       tem data OU tem ano diferente do ano mencionado na pasta.
    """
    folder_parts = _relative_folder_parts(file_path, input_dir)
    if not folder_parts:
        return None

    normalized_parts = [_normalize_text(p) for p in folder_parts]
    normalized_joined = "/".join(normalized_parts)

    # 1. Regras específicas da planilha (ex.: "Orlando" -> 2013)
    for rule in rule_set.text_rules:
        needle = _normalize_text(rule.padrao_pasta)
        if needle and needle in normalized_joined and rule.ano_destino is not None:
            dt = datetime(rule.ano_destino, 1, 1)
            desc = f"Regra da planilha: pasta contém '{rule.padrao_pasta}' -> ano {rule.ano_destino}"
            if rule.observacao:
                desc = f"{desc} ({rule.observacao})"
            return FolderRuleMatch(
                extracted_date=ExtractedDate(
                    dt=dt,
                    precision=DatePrecision.YEAR_ONLY,
                    source_detail=f"planilha:{rule.padrao_pasta}",
                ),
                date_rule=DateRule.REGRA_PLANILHA,
                alterar_metadata=rule.alterar_metadata,
                description=desc,
            )

    # 2. Detecção automática de ano no nome da pasta (da mais específica para a mais externa)
    if rule_set.year_in_folder_enabled:
        for folder_name in reversed(folder_parts):
            folder_date = extract_date_from_folder_name(folder_name, now=now)
            if folder_date is None:
                continue
            if current_chosen_date is None or current_chosen_date.dt.year != folder_date.dt.year:
                desc = (
                    f"Ano da pasta '{folder_name}' ({folder_date.dt.year}) "
                    f"priorizado sobre arquivo/metadata"
                )
                return FolderRuleMatch(
                    extracted_date=folder_date,
                    date_rule=DateRule.ANO_PASTA,
                    alterar_metadata=rule_set.year_in_folder_alter_metadata,
                    description=desc,
                )
            # Ano da pasta já coincide com o ano do arquivo/metadata: mantém a data mais precisa
            return None

    return None
