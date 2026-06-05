"""
Teste de importação para o script classificar_fotos.py e seu módulo de apoio.
Este arquivo tenta importar todos os pacotes e símbolos usados pelo código.
"""

import argparse
import os
import shutil
import sys
from pathlib import Path

import cv2

from classificar_fotos_helpers import (
    criar_pastas_saida,
    carregar_detectores,
    tem_pessoa,
    mover_ou_copiar,
    EXTENSOES_IMAGEM,
)

import classificar_fotos


def main() -> None:
    print("Import test passed: all required modules and symbols are available.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("Import test failed:")
        raise
