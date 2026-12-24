"""Modelos de dados, enums e estruturas de relatório."""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class MediaType(str, Enum):
    PHOTO = "PHOTO"
    VIDEO = "VIDEO"


class DatePrecision(str, Enum):
    FULL_DATETIME = "FULL_DATETIME"
    DATE_ONLY = "DATE_ONLY"
    YEAR_ONLY = "YEAR_ONLY"


class FileStatus(str, Enum):
    ORGANIZADO = "ORGANIZADO"
    DUPLICATA = "DUPLICATA"
    SEM_DATA = "SEM_DATA"
    CORROMPIDO = "CORROMPIDO"
    ERRO = "ERRO"


class DateRule(str, Enum):
    NOME_ARQUIVO = "NOME_ARQUIVO"
    METADATA_MAIS_ANTIGO = "METADATA_MAIS_ANTIGO"
    APENAS_METADATA = "APENAS_METADATA"
    APENAS_NOME = "APENAS_NOME"
    ANO_PASTA = "ANO_PASTA"
    REGRA_PLANILHA = "REGRA_PLANILHA"
    NENHUMA = "NENHUMA"


@dataclass(frozen=True)
class ExtractedDate:
    """Data extraída de nome de arquivo ou metadados, com sua precisão."""

    dt: datetime
    precision: DatePrecision
    source_detail: str = ""

    def format_for_report(self) -> str:
        if self.precision == DatePrecision.YEAR_ONLY:
            return f"{self.dt.year:04d}"
        if self.precision == DatePrecision.DATE_ONLY:
            return self.dt.strftime("%Y-%m-%d")
        return self.dt.strftime("%Y-%m-%d %H:%M:%S")

    def format_for_exif(self) -> str:
        return self.dt.strftime("%Y:%m:%d %H:%M:%S")


@dataclass
class ReportRecord:
    """Linha do relatório CSV de execução."""

    caminho_origem: str
    caminho_destino: str
    status: FileStatus
    data_nome_arquivo: str = ""
    data_metadata: str = ""
    data_escolhida: str = ""
    regra_aplicada: DateRule = DateRule.NENHUMA
    sha256: str = ""
    duplicata_de: str = ""
    localizacao_duplicata: str = ""
    observacao: str = ""

    def to_csv_dict(self) -> dict[str, str]:
        return {
            "caminho_origem": self.caminho_origem,
            "caminho_destino": self.caminho_destino,
            "status": self.status.value,
            "data_nome_arquivo": self.data_nome_arquivo,
            "data_metadata": self.data_metadata,
            "data_escolhida": self.data_escolhida,
            "regra_aplicada": self.regra_aplicada.value,
            "sha256": self.sha256,
            "duplicata_de": self.duplicata_de,
            "localizacao_duplicata": self.localizacao_duplicata,
            "observacao": self.observacao,
        }


@dataclass
class ExecutionSummary:
    """Contadores finais da execução."""

    total_lido: int = 0
    organizados: int = 0
    sem_data: int = 0
    duplicatas: int = 0
    corrompidos: int = 0
    erros: int = 0
    tempo_total_segundos: float = 0.0
