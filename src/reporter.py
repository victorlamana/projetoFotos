"""Geração do relatório CSV de execução (em lote e incremental/streaming)."""

import csv
from pathlib import Path
from types import TracebackType
from typing import IO, Iterable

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
    "duplicata_de",
    "localizacao_duplicata",
    "observacao",
)


class IncrementalCsvReporter:
    """Grava e faz flush linha a linha no CSV para preservar progresso em lotes grandes."""

    def __init__(self, report_path: Path) -> None:
        self._report_path = report_path
        self._handle: IO[str] | None = None
        self._writer: csv.DictWriter[str] | None = None

    def __enter__(self) -> "IncrementalCsvReporter":
        self._report_path.parent.mkdir(parents=True, exist_ok=True)
        self._handle = self._report_path.open("w", encoding="utf-8-sig", newline="")
        self._writer = csv.DictWriter(self._handle, fieldnames=CSV_FIELDNAMES)
        self._writer.writeheader()
        self._handle.flush()
        return self

    def write(self, record: ReportRecord) -> None:
        if self._writer is None or self._handle is None:
            raise RuntimeError("IncrementalCsvReporter precisa ser usado como context manager.")
        self._writer.writerow(record.to_csv_dict())
        self._handle.flush()

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if self._handle is not None:
            self._handle.flush()
            self._handle.close()
            self._handle = None
            self._writer = None


def write_csv_report(records: Iterable[ReportRecord], report_path: Path) -> None:
    """Grava o relatório CSV em UTF-8 com BOM para abertura direta no Excel (Windows)."""
    with IncrementalCsvReporter(report_path) as reporter:
        for record in records:
            reporter.write(record)
