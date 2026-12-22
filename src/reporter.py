"""Geração do relatório CSV de execução."""

import csv
from pathlib import Path
from typing import Iterable

from src.models import ReportRecord

CSV_FIELDNAMES: tuple[str, ...] = (
    "caminho_origem",
    "caminho_destino",
    "status",
    "data_nome_arquivo",
    "data_metadata",
    "data_escolhida",
    "regra_aplicada",
    "sha256",
    "observacao",
)


def write_csv_report(records: Iterable[ReportRecord], report_path: Path) -> None:
    """Grava o relatório CSV em UTF-8 com BOM para abertura direta no Excel (Windows)."""
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDNAMES)
        writer.writeheader()
        for record in records:
            writer.writerow(record.to_csv_dict())
