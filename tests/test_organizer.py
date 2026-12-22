"""Testes unitários e de integração end-to-end do organizador de mídia."""

import csv
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

import pytest
from PIL import Image

from src.config import AppConfig, REPORT_FILENAME
from src.date_extractor import choose_date, extract_date_from_filename, extract_date_from_metadata
from src.models import DatePrecision, DateRule, ExtractedDate, FileStatus
from src.naming import build_organized_filename, sanitize_filename
from src.organizer import run_organization

FIXED_NOW = datetime(2026, 6, 15, 12, 0, 0)


# ---------------------------------------------------------------------------
# Testes unitários: regex de datas no nome de arquivo
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "filename, expected_dt, expected_precision",
    [
        ("VID_20210715_143022.mp4", datetime(2021, 7, 15, 14, 30, 22), DatePrecision.FULL_DATETIME),
        ("PXL_20220304_180512345.MP.jpg", datetime(2022, 3, 4, 18, 5, 12), DatePrecision.FULL_DATETIME),
        ("2019-12-25_23-59-01_natal.jpg", datetime(2019, 12, 25, 23, 59, 1), DatePrecision.FULL_DATETIME),
        ("IMG-20200415-WA0001.jpg", datetime(2020, 4, 15, 0, 0, 0), DatePrecision.DATE_ONLY),
        ("foto_2018_08_09.png", datetime(2018, 8, 9, 0, 0, 0), DatePrecision.DATE_ONLY),
        ("viagem-2017-01-31.webp", datetime(2017, 1, 31, 0, 0, 0), DatePrecision.DATE_ONLY),
        ("aniversario_2015_vovo.jpg", datetime(2015, 1, 1, 0, 0, 0), DatePrecision.YEAR_ONLY),
        ("1998.jpg", datetime(1998, 1, 1, 0, 0, 0), DatePrecision.YEAR_ONLY),
    ],
)
def test_extract_date_from_filename_valid(filename, expected_dt, expected_precision):
    result = extract_date_from_filename(Path(filename), now=FIXED_NOW)
    assert result is not None
    assert result.dt == expected_dt
    assert result.precision == expected_precision


@pytest.mark.parametrize(
    "filename",
    [
        "foto_sem_data.jpg",
        "IMG_19850510.jpg",  # anterior a 1990
        "IMG_20290101.jpg",  # futuro
        "IMG_20200230.jpg",  # data inexistente
        "987202012345.jpg",  # dígitos colados, não é ano isolado
    ],
)
def test_extract_date_from_filename_invalid(filename):
    assert extract_date_from_filename(Path(filename), now=FIXED_NOW) is None


# ---------------------------------------------------------------------------
# Testes unitários: regra de desempate
# ---------------------------------------------------------------------------


def test_choose_date_rules():
    d_old = ExtractedDate(datetime(2018, 5, 1, 10, 0, 0), DatePrecision.FULL_DATETIME)
    d_new = ExtractedDate(datetime(2020, 6, 1, 10, 0, 0), DatePrecision.FULL_DATETIME)

    assert choose_date(None, None) == (None, DateRule.NENHUMA)
    assert choose_date(d_new, None) == (d_new, DateRule.APENAS_NOME)
    assert choose_date(None, d_old) == (d_old, DateRule.APENAS_METADATA)
    # Metadado mais antigo vence
    assert choose_date(d_new, d_old) == (d_old, DateRule.METADATA_MAIS_ANTIGO)
    # Nome do arquivo é padrão quando metadado não é mais antigo
    assert choose_date(d_old, d_new) == (d_old, DateRule.NOME_ARQUIVO)
    assert choose_date(d_old, d_old) == (d_old, DateRule.NOME_ARQUIVO)


# ---------------------------------------------------------------------------
# Testes unitários: padronização de nomes
# ---------------------------------------------------------------------------


def test_naming_standardization():
    sha = "abcdef1234567890"
    full = ExtractedDate(datetime(2021, 7, 15, 14, 30, 5), DatePrecision.FULL_DATETIME)
    assert build_organized_filename(Path("IMG_001.JPG"), full, sha) == "2021-07-15_14-30-05_abcdef.jpg"

    date_only = ExtractedDate(datetime(2020, 4, 15, 0, 0, 0), DatePrecision.DATE_ONLY)
    assert build_organized_filename(Path("IMG-20200415-WA0001.JPEG"), date_only, sha) == "2020-04-15_00-00-00_abcdef.jpeg"

    year_only = ExtractedDate(datetime(2015, 1, 1, 0, 0, 0), DatePrecision.YEAR_ONLY)
    assert (
        build_organized_filename(Path("Férias São Paulo 2015!.PNG"), year_only, sha)
        == "2015-00-00_ferias_sao_paulo_2015_abcdef.png"
    )
    assert sanitize_filename("___") == "arquivo"


# ---------------------------------------------------------------------------
# Teste end-to-end (requer exiftool e ffmpeg instalados — roda no container)
# ---------------------------------------------------------------------------


def _create_jpg(path: Path, color: tuple[int, int, int], exif_dt: str | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (64, 64), color=color)
    img.save(path, format="JPEG")
    if exif_dt:
        subprocess.run(
            ["exiftool", "-overwrite_original", f"-DateTimeOriginal={exif_dt}", str(path)],
            check=True,
            capture_output=True,
        )


def _create_mp4(path: Path, create_date: str | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=blue:s=64x64:d=1",
            "-pix_fmt",
            "yuv420p",
            str(path),
        ],
        check=True,
        capture_output=True,
    )
    if create_date:
        subprocess.run(
            [
                "exiftool",
                "-overwrite_original",
                f"-CreateDate={create_date}",
                f"-MediaCreateDate={create_date}",
                str(path),
            ],
            check=True,
            capture_output=True,
        )


@pytest.mark.skipif(
    shutil.which("exiftool") is None or shutil.which("ffmpeg") is None,
    reason="exiftool e ffmpeg necessários para teste end-to-end",
)
def test_end_to_end_dry_run_and_real_execution(tmp_path: Path):
    input_dir = tmp_path / "input"
    output_dry = tmp_path / "output_dry"
    output_real = tmp_path / "output_real"

    # 1. Foto com data no nome (2021-07-15) mas metadado MAIS ANTIGO (2019-03-10 09:00:00)
    _create_jpg(
        input_dir / "sub1" / "IMG-20210715-WA0001.jpg",
        color=(255, 0, 0),
        exif_dt="2019:03:10 09:00:00",
    )

    # 2. Foto com data no nome (2018-02-20) e metadado MAIS NOVO (2022-01-01) -> vence nome
    _create_jpg(
        input_dir / "2018-02-20_praia.jpg",
        color=(0, 255, 0),
        exif_dt="2022:01:01 12:00:00",
    )

    # 3. Foto apenas com ano no nome e sem metadado
    _create_jpg(input_dir / "natal_2015_familia.jpg", color=(0, 0, 255))

    # 4. Foto sem nenhuma data
    _create_jpg(input_dir / "foto_aleatoria.jpg", color=(123, 123, 123))

    # 5. Duplicatas idênticas (2 cópias byte a byte) -> AMBAS devem ir para Duplicatas/
    dup_src = input_dir / "dup_a" / "mesma_foto.jpg"
    dup_copy = input_dir / "dup_b" / "mesma_foto.jpg"
    _create_jpg(dup_src, color=(200, 100, 50))
    dup_copy.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(dup_src, dup_copy)

    # 6. Arquivo vazio (0 bytes) + arquivo corrompido
    (input_dir / "vazio.jpg").write_bytes(b"")
    (input_dir / "quebrado.mp4").write_bytes(b"nao e um video valido")

    # 7. Vídeo válido com data apenas nos metadados
    _create_mp4(input_dir / "clipe_familia.mp4", create_date="2020:11:05 16:45:00")

    # --- Execução 1: DRY-RUN ---
    summary_dry, records_dry = run_organization(
        AppConfig(input_dir=input_dir, output_dir=output_dry, dry_run=True)
    )
    assert summary_dry.total_lido == 9
    assert summary_dry.organizados == 4
    assert summary_dry.sem_data == 1
    assert summary_dry.duplicatas == 2
    assert summary_dry.corrompidos == 2
    assert summary_dry.erros == 0
    assert (output_dry / REPORT_FILENAME).exists()
    # Nenhum subdiretório de mídia deve ter sido criado no dry-run
    assert not (output_dry / "2019").exists()
    assert not (output_dry / "Duplicatas").exists()
    assert not (output_dry / "Corrompidos").exists()
    assert not (output_dry / "Sem_Data").exists()

    # --- Execução 2: REAL ---
    summary_real, records_real = run_organization(
        AppConfig(input_dir=input_dir, output_dir=output_real, dry_run=False)
    )
    assert summary_real.total_lido == 9
    assert summary_real.organizados == 4
    assert summary_real.sem_data == 1
    assert summary_real.duplicatas == 2
    assert summary_real.corrompidos == 2
    assert summary_real.erros == 0

    # Verifica pastas de saída
    assert len(list((output_real / "2019").glob("2019-03-10_09-00-00_*.jpg"))) == 1
    assert len(list((output_real / "2018").glob("2018-02-20_00-00-00_*.jpg"))) == 1
    assert len(list((output_real / "2015").glob("2015-00-00_natal_2015_familia_*.jpg"))) == 1
    assert len(list((output_real / "2020").glob("2020-11-05_16-45-00_*.mp4"))) == 1
    assert len(list((output_real / "Sem_Data").glob("foto_aleatoria.jpg"))) == 1
    assert len(list((output_real / "Duplicatas").glob("mesma_foto_dup*.jpg"))) == 2
    assert len(list((output_real / "Corrompidos").iterdir())) == 2

    # Verifica que o metadado da foto de 2018 foi atualizado para 2018-02-20
    foto_2018 = next((output_real / "2018").glob("*.jpg"))
    meta_after = extract_date_from_metadata(foto_2018)
    assert meta_after is not None
    assert meta_after.dt == datetime(2018, 2, 20, 0, 0, 0)

    # Verifica colunas exatas do CSV
    with (output_real / REPORT_FILENAME).open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames == [
            "caminho_origem",
            "caminho_destino",
            "status",
            "data_nome_arquivo",
            "data_metadata",
            "data_escolhida",
            "regra_aplicada",
            "sha256",
            "observacao",
        ]
        rows = list(reader)
        assert len(rows) == 9
        rules_by_origin = {Path(r["caminho_origem"]).name: r["regra_aplicada"] for r in rows}
        assert rules_by_origin["IMG-20210715-WA0001.jpg"] == DateRule.METADATA_MAIS_ANTIGO.value
        assert rules_by_origin["2018-02-20_praia.jpg"] == DateRule.NOME_ARQUIVO.value
        assert rules_by_origin["natal_2015_familia.jpg"] == DateRule.APENAS_NOME.value
        assert rules_by_origin["clipe_familia.mp4"] == DateRule.APENAS_METADATA.value
        assert rules_by_origin["foto_aleatoria.jpg"] == DateRule.NENHUMA.value
