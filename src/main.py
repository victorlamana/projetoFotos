"""Ponto de entrada CLI do organizador de fotos e vídeos."""

import argparse
import logging
import os
import sys
from pathlib import Path

from src.config import AppConfig, DEFAULT_RULES_FILENAME, DEFAULT_WORKERS
from src.organizer import run_organization


def _parse_bool_env(value: str | None, default: bool = True) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "sim", "on"}


def parse_args(argv: list[str] | None = None) -> AppConfig:
    env_input = os.getenv("INPUT_DIR", "/data/input")
    env_output = os.getenv("OUTPUT_DIR", "/data/output")
    env_dry_run = _parse_bool_env(os.getenv("DRY_RUN"), default=True)
    env_log_level = os.getenv("LOG_LEVEL", "INFO").upper()
    env_rules_file = os.getenv("RULES_FILE", DEFAULT_RULES_FILENAME)
    try:
        env_workers = max(1, int(os.getenv("WORKERS", str(DEFAULT_WORKERS))))
    except ValueError:
        env_workers = DEFAULT_WORKERS

    parser = argparse.ArgumentParser(
        prog="organizador-fotos",
        description=(
            "Organiza, deduplica, valida e padroniza fotos e vídeos de backup "
            "familiar sem modificar os arquivos originais."
        ),
    )
    parser.add_argument(
        "--input",
        dest="input_dir",
        type=Path,
        default=Path(env_input),
        help=f"Pasta de entrada somente leitura (padrão: {env_input})",
    )
    parser.add_argument(
        "--output",
        dest="output_dir",
        type=Path,
        default=Path(env_output),
        help=f"Pasta de saída para arquivos organizados e relatório (padrão: {env_output})",
    )

    dry_run_group = parser.add_mutually_exclusive_group()
    dry_run_group.add_argument(
        "--dry-run",
        dest="dry_run",
        action="store_true",
        help="Simula toda a execução e gera apenas o relatório CSV, sem copiar arquivos.",
    )
    dry_run_group.add_argument(
        "--no-dry-run",
        dest="dry_run",
        action="store_false",
        help="Executa a cópia real dos arquivos e gravação de metadados.",
    )
    parser.set_defaults(dry_run=env_dry_run)

    parser.add_argument(
        "--log-level",
        dest="log_level",
        default=env_log_level,
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help=f"Nível de detalhe dos logs (padrão: {env_log_level})",
    )
    parser.add_argument(
        "--workers",
        dest="workers",
        type=int,
        default=env_workers,
        help=f"Número de threads paralelas na Fase 1 (padrão: {env_workers})",
    )
    parser.add_argument(
        "--rules-file",
        dest="rules_file",
        type=Path,
        default=Path(env_rules_file) if env_rules_file else None,
        help=f"Caminho da planilha CSV de regras por pasta (padrão: {env_rules_file})",
    )

    args = parser.parse_args(argv)
    return AppConfig(
        input_dir=args.input_dir,
        output_dir=args.output_dir,
        dry_run=args.dry_run,
        log_level=args.log_level,
        workers=max(1, args.workers),
        rules_file=args.rules_file,
    )


def configure_logging(level_name: str) -> None:
    level = getattr(logging, level_name.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-8s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        stream=sys.stdout,
        force=True,
    )


def main(argv: list[str] | None = None) -> int:
    config = parse_args(argv)
    configure_logging(config.log_level)

    try:
        summary, _ = run_organization(config)
    except Exception as exc:
        logging.getLogger(__name__).error("Falha fatal na execução: %s", exc)
        return 1

    return 0 if summary.erros == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
