"""Padronização de metadados (exiftool persistente) e mtime (os.utime) na cópia."""

import logging
import os
import subprocess
from pathlib import Path
from types import TracebackType

from src.config import SUBPROCESS_TIMEOUT_SECONDS
from src.models import ExtractedDate, MediaType

logger = logging.getLogger(__name__)


def _build_tag_args(media_type: MediaType, exif_str: str) -> list[str]:
    if media_type == MediaType.PHOTO:
        return [
            f"-DateTimeOriginal={exif_str}",
            f"-CreateDate={exif_str}",
            f"-ModifyDate={exif_str}",
        ]
    return [
        f"-CreateDate={exif_str}",
        f"-MediaCreateDate={exif_str}",
        f"-TrackCreateDate={exif_str}",
        f"-ModifyDate={exif_str}",
    ]


class ExifToolSession:
    """Mantém um processo `exiftool -stay_open True` ativo para evitar overhead de Perl por arquivo."""

    def __init__(self) -> None:
        self._proc: subprocess.Popen[str] | None = None
        self._counter: int = 0

    def __enter__(self) -> "ExifToolSession":
        self._start()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def _start(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            return
        try:
            self._proc = subprocess.Popen(
                [
                    "exiftool",
                    "-stay_open",
                    "True",
                    "-@",
                    "-",
                    "-common_args",
                    "-charset",
                    "filename=utf8",
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )
        except OSError as exc:
            logger.warning("Não foi possível iniciar exiftool persistente: %s", exc)
            self._proc = None

    def close(self) -> None:
        if self._proc is None:
            return
        try:
            if self._proc.poll() is None and self._proc.stdin is not None:
                self._proc.stdin.write("-stay_open\nFalse\n")
                self._proc.stdin.flush()
                self._proc.wait(timeout=10)
        except Exception:
            try:
                self._proc.kill()
            except OSError:
                pass
        finally:
            self._proc = None

    def write_tags(self, dest_path: Path, tag_args: list[str]) -> str | None:
        """Executa escrita de tags na sessão persistente. Retorna aviso ou None se OK."""
        if self._proc is None or self._proc.poll() is not None:
            self._start()
        if self._proc is None or self._proc.stdin is None or self._proc.stdout is None:
            return _write_tags_oneshot(dest_path, tag_args)

        self._counter += 1
        sentinel = f"{{ready{self._counter}}}"
        payload = "\n".join(
            [
                "-overwrite_original",
                *tag_args,
                str(dest_path),
                f"-execute{self._counter}",
                "",
            ]
        )

        try:
            self._proc.stdin.write(payload)
            self._proc.stdin.flush()

            lines: list[str] = []
            while True:
                line = self._proc.stdout.readline()
                if line == "":
                    # Processo encerrou inesperadamente; reinicia na próxima chamada
                    self.close()
                    return _write_tags_oneshot(dest_path, tag_args)
                stripped = line.rstrip("\r\n")
                if stripped == sentinel:
                    break
                if stripped:
                    lines.append(stripped)
        except OSError as exc:
            logger.warning("Erro na sessão exiftool persistente (%s): %s", dest_path, exc)
            self.close()
            return _write_tags_oneshot(dest_path, tag_args)

        error_lines = [ln for ln in lines if ln.startswith("Error:")]
        if error_lines:
            msg = f"Aviso ao gravar metadados via exiftool: {error_lines[0]}"
            logger.warning("%s (%s)", msg, dest_path)
            return msg

        if any("weren't updated" in ln or "0 image files updated" in ln for ln in lines):
            detail = next((ln for ln in lines if ln.startswith("Warning:")), lines[0] if lines else "arquivo não atualizado")
            msg = f"Aviso ao gravar metadados via exiftool: {detail}"
            logger.warning("%s (%s)", msg, dest_path)
            return msg

        return None


def _write_tags_oneshot(dest_path: Path, tag_args: list[str]) -> str | None:
    cmd = [
        "exiftool",
        "-overwrite_original",
        "-charset",
        "filename=utf8",
        *tag_args,
        str(dest_path),
    ]
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=SUBPROCESS_TIMEOUT_SECONDS,
            check=False,
        )
        if result.returncode != 0:
            stderr_lines = (result.stderr or "").strip().splitlines()
            detail = stderr_lines[0] if stderr_lines else f"exit code {result.returncode}"
            msg = f"Aviso ao gravar metadados via exiftool: {detail}"
            logger.warning("%s (%s)", msg, dest_path)
            return msg
    except subprocess.TimeoutExpired:
        msg = "Aviso: timeout ao gravar metadados via exiftool"
        logger.warning("%s (%s)", msg, dest_path)
        return msg
    except OSError as exc:
        msg = f"Aviso ao invocar exiftool: {exc}"
        logger.warning("%s (%s)", msg, dest_path)
        return msg
    return None


def apply_metadata_and_mtime(
    dest_path: Path,
    media_type: MediaType,
    chosen_date: ExtractedDate,
    exif_session: ExifToolSession | None = None,
) -> str | None:
    """Grava a data escolhida nos metadados e sincroniza o mtime da cópia.

    Retorna uma mensagem de aviso caso ocorra erro em formato não suportado,
    sem nunca interromper ou invalidar a cópia do arquivo.
    """
    warnings: list[str] = []
    exif_str = chosen_date.format_for_exif()
    tag_args = _build_tag_args(media_type, exif_str)

    if exif_session is not None:
        exif_warning = exif_session.write_tags(dest_path, tag_args)
    else:
        exif_warning = _write_tags_oneshot(dest_path, tag_args)

    if exif_warning:
        warnings.append(exif_warning)

    try:
        timestamp = chosen_date.dt.timestamp()
        os.utime(dest_path, (timestamp, timestamp))
    except (OSError, OverflowError, ValueError) as exc:
        msg = f"Aviso ao sincronizar mtime (os.utime): {exc}"
        logger.warning("%s (%s)", msg, dest_path)
        warnings.append(msg)

    return "; ".join(warnings) if warnings else None
