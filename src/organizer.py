"""Orquestração principal: varredura, validação paralela, deduplicação, organização e CSV incremental."""

import logging
import os
import shutil
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import nullcontext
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
from src.folder_rules import evaluate_folder_rules, load_folder_rules
from src.hasher import compute_sha256
from src.metadata_writer import ExifToolSession, apply_metadata_and_mtime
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
from src.reporter import IncrementalCsvReporter
from src.validator import validate_media_file

logger = logging.getLogger(__name__)


@dataclass
class _ScannedItem:
    path: Path
    media_type: MediaType
    sha256: str = ""
    error_reason: str = ""
    unexpected_error: str = ""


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


def _scan_single_file(file_path: Path, media_type: MediaType) -> _ScannedItem:
    """Valida integridade e calcula SHA-256 de um único arquivo (thread-safe)."""
    try:
        is_valid, reason = validate_media_file(file_path, media_type)
        if not is_valid:
            return _ScannedItem(
                path=file_path,
                media_type=media_type,
                error_reason=reason,
            )
        file_hash = compute_sha256(file_path)
        return _ScannedItem(
            path=file_path,
            media_type=media_type,
            sha256=file_hash,
        )
    except Exception as exc:
        logger.exception("Erro inesperado na Fase 1 ao processar %s", file_path)
        return _ScannedItem(
            path=file_path,
            media_type=media_type,
            unexpected_error=f"Erro inesperado na validação/hash: {exc}",
        )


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
    report_path = config.output_dir / REPORT_FILENAME
    workers = max(1, config.workers)
    folder_rules = load_folder_rules(config.rules_file)

    mode_label = "SIMULAÇÃO (DRY-RUN)" if config.dry_run else "EXECUÇÃO REAL"
    logger.info("Iniciando organização em modo %s (workers=%d)", mode_label, workers)
    logger.info("Origem (somente leitura): %s", config.input_dir)
    logger.info("Destino: %s", config.output_dir)

    media_files = discover_media_files(config.input_dir)
    summary.total_lido = len(media_files)
    logger.info("Arquivos de mídia encontrados: %d", summary.total_lido)

    # Fase 1: Validação de integridade + cálculo de SHA-256 em paralelo,
    # preservando a ordem determinística de descoberta para escolha da 1ª ocorrência.
    scanned_results: list[_ScannedItem | None] = [None] * len(media_files)
    if media_files:
        if workers == 1:
            for idx, (file_path, media_type) in enumerate(
                tqdm(
                    media_files,
                    desc="Fase 1/2 - Validando e calculando SHA-256",
                    unit="arq",
                )
            ):
                scanned_results[idx] = _scan_single_file(file_path, media_type)
        else:
            with ThreadPoolExecutor(max_workers=workers) as executor:
                future_to_idx = {
                    executor.submit(_scan_single_file, file_path, media_type): idx
                    for idx, (file_path, media_type) in enumerate(media_files)
                }
                with tqdm(
                    total=len(media_files),
                    desc=f"Fase 1/2 - Validando e calculando SHA-256 ({workers}x)",
                    unit="arq",
                ) as pbar:
                    for future in as_completed(future_to_idx):
                        idx = future_to_idx[future]
                        scanned_results[idx] = future.result()
                        pbar.update(1)

    corrupted_items: list[_ScannedItem] = []
    valid_by_hash: dict[str, list[_ScannedItem]] = defaultdict(list)

    with IncrementalCsvReporter(report_path) as reporter:
        def _emit(record: ReportRecord) -> None:
            records.append(record)
            reporter.write(record)

        for item in scanned_results:
            if item is None:
                continue
            if item.unexpected_error:
                summary.erros += 1
                _emit(
                    ReportRecord(
                        caminho_origem=str(item.path),
                        caminho_destino="",
                        status=FileStatus.ERRO,
                        regra_aplicada=DateRule.NENHUMA,
                        observacao=item.unexpected_error,
                    )
                )
            elif item.error_reason:
                corrupted_items.append(item)
            else:
                valid_by_hash[item.sha256].append(item)

        # Separa 1ª ocorrência (organizada normalmente) vs ocorrências extras (Duplicatas/)
        primary_items: list[_ScannedItem] = []
        duplicates_by_primary: dict[Path, list[_ScannedItem]] = {}
        extra_duplicates: list[tuple[_ScannedItem, _ScannedItem, int]] = []

        for group in valid_by_hash.values():
            primary = group[0]
            primary_items.append(primary)
            if len(group) > 1:
                extras = group[1:]
                duplicates_by_primary[primary.path] = extras
                for idx, dup_item in enumerate(extras, start=1):
                    extra_duplicates.append((primary, dup_item, idx))

        # Extração de metadados em lote para todos os arquivos principais (1ª ocorrência)
        logger.info(
            "Extraindo metadados via exiftool para %d arquivo(s) principal(is)...",
            len(primary_items),
        )
        metadata_dates = (
            extract_metadata_dates_batch([item.path for item in primary_items])
            if primary_items
            else {}
        )

        total_phase2 = len(corrupted_items) + len(extra_duplicates) + len(primary_items)
        exif_ctx = nullcontext(None) if config.dry_run else ExifToolSession()

        # Fase 2: Cópia / simulação, padronização de nomes, metadados persistentes e CSV streaming
        with exif_ctx as exif_session, tqdm(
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
                    _emit(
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
                    _emit(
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

            # 2B. Duplicatas extras (2ª ocorrência em diante vão para Duplicatas/)
            for primary, item, idx in extra_duplicates:
                try:
                    dest_path = build_duplicate_path(
                        config.output_dir,
                        item.path,
                        dup_index=idx,
                        reserved=reserved_destinations,
                    )
                    _copy_file(item.path, dest_path, config.dry_run)
                    summary.duplicatas += 1
                    same_dir = item.path.parent == primary.path.parent
                    loc_label = "MESMA_PASTA" if same_dir else "PASTA_DIFERENTE"
                    loc_text = "mesma pasta" if same_dir else "pasta diferente"
                    obs = f"Duplicata #{idx} de {primary.path} ({loc_text})"
                    if config.dry_run:
                        obs = f"[DRY-RUN] {obs}"
                    _emit(
                        ReportRecord(
                            caminho_origem=str(item.path),
                            caminho_destino=str(dest_path),
                            status=FileStatus.DUPLICATA,
                            regra_aplicada=DateRule.NENHUMA,
                            sha256=item.sha256,
                            duplicata_de=str(primary.path),
                            localizacao_duplicata=loc_label,
                            observacao=obs,
                        )
                    )
                except Exception as exc:
                    logger.exception("Erro ao copiar duplicata %s", item.path)
                    summary.erros += 1
                    _emit(
                        ReportRecord(
                            caminho_origem=str(item.path),
                            caminho_destino="",
                            status=FileStatus.ERRO,
                            regra_aplicada=DateRule.NENHUMA,
                            sha256=item.sha256,
                            duplicata_de=str(primary.path),
                            observacao=f"Erro ao copiar duplicata: {exc}",
                        )
                    )
                finally:
                    pbar.update(1)

            # 2C. Arquivos principais (1ª ocorrência) -> Organizados ou Sem_Data
            for item in primary_items:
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

                    # Avalia planilha de regras específicas e ano no nome da pasta
                    folder_match = evaluate_folder_rules(
                        item.path,
                        config.input_dir,
                        chosen_date,
                        folder_rules,
                    )
                    should_write_metadata = True
                    folder_rule_notes: list[str] = []
                    if folder_match is not None:
                        chosen_date = folder_match.extracted_date
                        rule = folder_match.date_rule
                        should_write_metadata = folder_match.alterar_metadata
                        used_fs_date = False
                        folder_rule_notes.append(folder_match.description)
                        if not should_write_metadata:
                            folder_rule_notes.append(
                                "Metadata preservado (não alterado pela regra da planilha)"
                            )

                    fn_str = filename_date.format_for_report() if filename_date else ""
                    meta_str = metadata_date.format_for_report() if metadata_date else ""

                    # Informações de duplicatas associadas a esta 1ª ocorrência
                    item_dups = duplicates_by_primary.get(item.path, [])
                    primary_dup_loc = ""
                    primary_dup_note = ""
                    if item_dups:
                        has_same = any(d.path.parent == item.path.parent for d in item_dups)
                        has_diff = any(d.path.parent != item.path.parent for d in item_dups)
                        if has_same and has_diff:
                            primary_dup_loc = "MESMA_E_DIFERENTE"
                        elif has_same:
                            primary_dup_loc = "MESMA_PASTA"
                        else:
                            primary_dup_loc = "PASTA_DIFERENTE"
                        dup_paths_str = ", ".join(str(d.path) for d in item_dups)
                        primary_dup_note = (
                            f"Original mantido; {len(item_dups)} duplicata(s) encontrada(s) em: {dup_paths_str}"
                        )

                    if chosen_date is None:
                        base_dest = config.output_dir / DIR_SEM_DATA / item.path.name
                        dest_path = resolve_collision(base_dest, reserved_destinations)
                        _copy_file(item.path, dest_path, config.dry_run)
                        summary.sem_data += 1
                        obs_parts = ["Nenhuma data válida encontrada no nome ou metadados"]
                        if primary_dup_note:
                            obs_parts.append(primary_dup_note)
                        if config.dry_run:
                            obs_parts.insert(0, "[DRY-RUN]")
                        _emit(
                            ReportRecord(
                                caminho_origem=str(item.path),
                                caminho_destino=str(dest_path),
                                status=FileStatus.SEM_DATA,
                                data_nome_arquivo=fn_str,
                                data_metadata=meta_str,
                                data_escolhida="",
                                regra_aplicada=rule,
                                sha256=item.sha256,
                                localizacao_duplicata=primary_dup_loc,
                                observacao="; ".join(obs_parts),
                            )
                        )
                    else:
                        year_dir = config.output_dir / f"{chosen_date.dt.year:04d}"
                        new_name = build_organized_filename(item.path, chosen_date, item.sha256)
                        dest_path = resolve_collision(year_dir / new_name, reserved_destinations)
                        _copy_file(item.path, dest_path, config.dry_run)

                        obs_parts = []
                        if primary_dup_note:
                            obs_parts.append(primary_dup_note)
                        if folder_rule_notes:
                            obs_parts.extend(folder_rule_notes)
                        if used_fs_date:
                            obs_parts.append(
                                "Data obtida do sistema de arquivos (mais antiga entre criado/modificado/acessado)"
                            )
                        if config.dry_run:
                            obs_parts.append("[DRY-RUN] Arquivo não copiado (simulação)")
                        elif should_write_metadata:
                            meta_warning = apply_metadata_and_mtime(
                                dest_path,
                                item.media_type,
                                chosen_date,
                                exif_session=exif_session,
                            )
                            if meta_warning:
                                obs_parts.append(meta_warning)

                        summary.organizados += 1
                        _emit(
                            ReportRecord(
                                caminho_origem=str(item.path),
                                caminho_destino=str(dest_path),
                                status=FileStatus.ORGANIZADO,
                                data_nome_arquivo=fn_str,
                                data_metadata=meta_str,
                                data_escolhida=chosen_date.format_for_report(),
                                regra_aplicada=rule,
                                sha256=item.sha256,
                                localizacao_duplicata=primary_dup_loc,
                                observacao="; ".join(obs_parts),
                            )
                        )
                except Exception as exc:
                    logger.exception("Erro ao organizar arquivo %s", item.path)
                    summary.erros += 1
                    _emit(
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
