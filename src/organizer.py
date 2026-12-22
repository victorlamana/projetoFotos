"""Orquestração principal: varredura, validação, deduplicação, organização e relatório."""

import logging
import os
import shutil
import time
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from tqdm import tqdm

from src.config import (
    AppConfig,
    DIR_CORROMPIDOS,
    DIR_SEM_DATA,
    PHOTO_EXTENSIONS,
    REPORT_FILENAME,
    VIDEO_EXTENSIONS,
)
from src.date_extractor import (
    choose_date,
    extract_date_from_filename,
    extract_metadata_dates_batch,
    extract_oldest_filesystem_date,
)
from src.hasher import compute_sha256
from src.metadata_writer import apply_metadata_and_mtime
from src.models import (
    DateRule,
    ExecutionSummary,
    FileStatus,
    MediaType,
    ReportRecord,
)
from src.naming import (
    build_duplicate_path,
    build_organized_filename,
    resolve_collision,
)
from src.reporter import write_csv_report
from src.validator import validate_media_file

logger = logging.getLogger(__name__)


@dataclass
class _ScannedItem:
    path: Path
    media_type: MediaType
    sha256: str = ""
    error_reason: str = ""


def classify_extension(file_path: Path) -> MediaType | None:
    """Identifica se a extensão do arquivo pertence ao escopo de fotos ou vídeos."""
    ext = file_path.suffix.lower()
    if ext in PHOTO_EXTENSIONS:
        return MediaType.PHOTO
    if ext in VIDEO_EXTENSIONS:
        return MediaType.VIDEO
    return None


def discover_media_files(input_dir: Path) -> list[tuple[Path, MediaType]]:
    """Percorre recursivamente o diretório de entrada e retorna arquivos de mídia ordenados."""
    discovered: list[tuple[Path, MediaType]] = []
    for root, dirs, files in os.walk(input_dir):
        dirs.sort()
        for filename in sorted(files):
            full_path = Path(root) / filename
            media_type = classify_extension(full_path)
            if media_type is not None:
                discovered.append((full_path, media_type))
    return discovered


def _copy_file(src: Path, dest: Path, dry_run: bool) -> None:
    if dry_run:
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)


def run_organization(config: AppConfig) -> tuple[ExecutionSummary, list[ReportRecord]]:
    """Executa todo o pipeline de validação, deduplicação e organização."""
    start_time = time.perf_counter()
    summary = ExecutionSummary()
    records: list[ReportRecord] = []
    reserved_destinations: set[Path] = set()

    if not config.input_dir.exists() or not config.input_dir.is_dir():
        raise FileNotFoundError(f"Diretório de entrada não encontrado: {config.input_dir}")

    config.output_dir.mkdir(parents=True, exist_ok=True)
    mode_label = "SIMULAÇÃO (DRY-RUN)" if config.dry_run else "EXECUÇÃO REAL"
    logger.info("Iniciando organização em modo %s", mode_label)
    logger.info("Origem (somente leitura): %s", config.input_dir)
    logger.info("Destino: %s", config.output_dir)

    media_files = discover_media_files(config.input_dir)
    summary.total_lido = len(media_files)
    logger.info("Arquivos de mídia encontrados: %d", summary.total_lido)

    corrupted_items: list[_ScannedItem] = []
    valid_by_hash: dict[str, list[_ScannedItem]] = defaultdict(list)

    # Fase 1: Validação de integridade + cálculo de SHA-256
    for file_path, media_type in tqdm(
        media_files,
        desc="Fase 1/2 - Validando e calculando SHA-256",
        unit="arq",
    ):
        try:
            is_valid, reason = validate_media_file(file_path, media_type)
            if not is_valid:
                corrupted_items.append(
                    _ScannedItem(
                        path=file_path,
                        media_type=media_type,
                        error_reason=reason,
                    )
                )
                continue

            file_hash = compute_sha256(file_path)
            valid_by_hash[file_hash].append(
                _ScannedItem(
                    path=file_path,
                    media_type=media_type,
                    sha256=file_hash,
                )
            )
        except Exception as exc:
            logger.exception("Erro inesperado na Fase 1 ao processar %s", file_path)
            summary.erros += 1
            records.append(
                ReportRecord(
                    caminho_origem=str(file_path),
                    caminho_destino="",
                    status=FileStatus.ERRO,
                    regra_aplicada=DateRule.NENHUMA,
                    observacao=f"Erro inesperado na validação/hash: {exc}",
                )
            )

    # Separa grupos de duplicatas vs arquivos únicos
    duplicate_groups: list[list[_ScannedItem]] = []
    unique_items: list[_ScannedItem] = []
    for group in valid_by_hash.values():
        if len(group) > 1:
            duplicate_groups.append(group)
        else:
            unique_items.append(group[0])

    # Extração de metadados em lote apenas para arquivos válidos e únicos
    logger.info(
        "Extraindo metadados via exiftool para %d arquivo(s) único(s)...",
        len(unique_items),
    )
    metadata_dates = (
        extract_metadata_dates_batch([item.path for item in unique_items])
        if unique_items
        else {}
    )

    total_phase2 = (
        len(corrupted_items)
        + sum(len(g) for g in duplicate_groups)
        + len(unique_items)
    )

    # Fase 2: Cópia / simulação, padronização de nomes e metadados
    with tqdm(
        total=total_phase2,
        desc="Fase 2/2 - Organizando e padronizando",
        unit="arq",
    ) as pbar:
        # 2A. Corrompidos
        for item in corrupted_items:
            try:
                base_dest = config.output_dir / DIR_CORROMPIDOS / item.path.name
                dest_path = resolve_collision(base_dest, reserved_destinations)
                _copy_file(item.path, dest_path, config.dry_run)
                summary.corrompidos += 1
                obs = item.error_reason
                if config.dry_run:
                    obs = f"[DRY-RUN] {obs}"
                records.append(
                    ReportRecord(
                        caminho_origem=str(item.path),
                        caminho_destino=str(dest_path),
                        status=FileStatus.CORROMPIDO,
                        regra_aplicada=DateRule.NENHUMA,
                        observacao=obs,
                    )
                )
            except Exception as exc:
                logger.exception("Erro ao copiar arquivo corrompido %s", item.path)
                summary.erros += 1
                records.append(
                    ReportRecord(
                        caminho_origem=str(item.path),
                        caminho_destino="",
                        status=FileStatus.ERRO,
                        regra_aplicada=DateRule.NENHUMA,
                        observacao=f"Erro ao copiar corrompido: {exc}",
                    )
                )
            finally:
                pbar.update(1)

        # 2B. Duplicatas (TODAS as ocorrências vão para Duplicatas/)
        for group in duplicate_groups:
            group_size = len(group)
            for idx, item in enumerate(group, start=1):
                try:
                    dest_path = build_duplicate_path(
                        config.output_dir,
                        item.path,
                        dup_index=idx,
                        reserved=reserved_destinations,
                    )
                    _copy_file(item.path, dest_path, config.dry_run)
                    summary.duplicatas += 1
                    obs = f"Duplicata idêntica (ocorrência {idx} de {group_size})"
                    if config.dry_run:
                        obs = f"[DRY-RUN] {obs}"
                    records.append(
                        ReportRecord(
                            caminho_origem=str(item.path),
                            caminho_destino=str(dest_path),
                            status=FileStatus.DUPLICATA,
                            regra_aplicada=DateRule.NENHUMA,
                            sha256=item.sha256,
                            observacao=obs,
                        )
                    )
                except Exception as exc:
                    logger.exception("Erro ao copiar duplicata %s", item.path)
                    summary.erros += 1
                    records.append(
                        ReportRecord(
                            caminho_origem=str(item.path),
                            caminho_destino="",
                            status=FileStatus.ERRO,
                            regra_aplicada=DateRule.NENHUMA,
                            sha256=item.sha256,
                            observacao=f"Erro ao copiar duplicata: {exc}",
                        )
                    )
                finally:
                    pbar.update(1)

        # 2C. Únicos válidos -> Organizados ou Sem_Data
        for item in unique_items:
            try:
                filename_date = extract_date_from_filename(item.path)
                metadata_date = metadata_dates.get(item.path)
                if filename_date is None and metadata_date is None:
                    metadata_date = extract_oldest_filesystem_date(item.path)
                chosen_date, rule = choose_date(filename_date, metadata_date)
                used_fs_date = (
                    metadata_date is not None
                    and metadata_date.source_detail == "filesystem:oldest"
                )

                fn_str = filename_date.format_for_report() if filename_date else ""
                meta_str = metadata_date.format_for_report() if metadata_date else ""

                if chosen_date is None:
                    base_dest = config.output_dir / DIR_SEM_DATA / item.path.name
                    dest_path = resolve_collision(base_dest, reserved_destinations)
                    _copy_file(item.path, dest_path, config.dry_run)
                    summary.sem_data += 1
                    obs = "Nenhuma data válida encontrada no nome ou metadados"
                    if config.dry_run:
                        obs = f"[DRY-RUN] {obs}"
                    records.append(
                        ReportRecord(
                            caminho_origem=str(item.path),
                            caminho_destino=str(dest_path),
                            status=FileStatus.SEM_DATA,
                            data_nome_arquivo=fn_str,
                            data_metadata=meta_str,
                            data_escolhida="",
                            regra_aplicada=rule,
                            sha256=item.sha256,
                            observacao=obs,
                        )
                    )
                else:
                    year_dir = config.output_dir / f"{chosen_date.dt.year:04d}"
                    new_name = build_organized_filename(item.path, chosen_date, item.sha256)
                    dest_path = resolve_collision(year_dir / new_name, reserved_destinations)
                    _copy_file(item.path, dest_path, config.dry_run)

                    obs_parts: list[str] = []
                    if used_fs_date:
                        obs_parts.append(
                            "Data obtida do sistema de arquivos (mais antiga entre criado/modificado/acessado)"
                        )
                    if config.dry_run:
                        obs_parts.append("[DRY-RUN] Arquivo não copiado (simulação)")
                    else:
                        meta_warning = apply_metadata_and_mtime(
                            dest_path,
                            item.media_type,
                            chosen_date,
                        )
                        if meta_warning:
                            obs_parts.append(meta_warning)

                    summary.organizados += 1
                    records.append(
                        ReportRecord(
                            caminho_origem=str(item.path),
                            caminho_destino=str(dest_path),
                            status=FileStatus.ORGANIZADO,
                            data_nome_arquivo=fn_str,
                            data_metadata=meta_str,
                            data_escolhida=chosen_date.format_for_report(),
                            regra_aplicada=rule,
                            sha256=item.sha256,
                            observacao="; ".join(obs_parts),
                        )
                    )
            except Exception as exc:
                logger.exception("Erro ao organizar arquivo %s", item.path)
                summary.erros += 1
                records.append(
                    ReportRecord(
                        caminho_origem=str(item.path),
                        caminho_destino="",
                        status=FileStatus.ERRO,
                        regra_aplicada=DateRule.NENHUMA,
                        sha256=item.sha256,
                        observacao=f"Erro ao organizar: {exc}",
                    )
                )
            finally:
                pbar.update(1)

    report_path = config.output_dir / REPORT_FILENAME
    write_csv_report(records, report_path)

    summary.tempo_total_segundos = time.perf_counter() - start_time
    _log_summary(summary, report_path, config.dry_run)
    return summary, records


def _log_summary(summary: ExecutionSummary, report_path: Path, dry_run: bool) -> None:
    logger.info("=" * 60)
    logger.info(
        "RESUMO DA EXECUÇÃO (%s)",
        "DRY-RUN / SIMULAÇÃO" if dry_run else "EXECUÇÃO REAL",
    )
    logger.info("=" * 60)
    logger.info("Total de arquivos lidos : %d", summary.total_lido)
    logger.info("Organizados (por ano)   : %d", summary.organizados)
    logger.info("Sem data                : %d", summary.sem_data)
    logger.info("Duplicatas              : %d", summary.duplicatas)
    logger.info("Corrompidos             : %d", summary.corrompidos)
    logger.info("Erros inesperados       : %d", summary.erros)
    logger.info("Tempo total             : %.2fs", summary.tempo_total_segundos)
    logger.info("Relatório CSV gerado em : %s", report_path)
    logger.info("=" * 60)
