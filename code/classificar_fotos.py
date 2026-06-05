"""
classificar_fotos.py
====================
Script principal para classificar fotos em uma pasta de acordo com a presença
ou ausência de pessoas, usando o módulo de apoio `classificar_fotos_helpers.py`.

Uso
---
    python3 classificar_fotos.py [--pasta <caminho>] [--copiar] [--verbose]

Exemplo
-------
    python3 classificar_fotos.py --pasta /mnt/projetofotos --copiar
    
"""

import argparse
import sys
from pathlib import Path

from classificar_fotos_helpers import (
    criar_pastas_saida,
    carregar_detectores,
    tem_pessoa,
    mover_ou_copiar,
    EXTENSOES_IMAGEM,
)


def processar_pasta(pasta_raiz: str, copiar: bool = False, verbose: bool = False) -> None:
    """
    Varre `pasta_raiz` em busca de imagens e as classifica em subpastas.

    Parâmetros
    ----------
    pasta_raiz : str
        Caminho da pasta que contém as fotos a classificar.
    copiar : bool
        Se True, copia os arquivos; se False (padrão), move.
    verbose : bool
        Exibe informações detalhadas de cada arquivo.
    """
    raiz = Path(pasta_raiz).resolve()

    if not raiz.is_dir():
        print(f"[erro] Pasta não encontrada: {raiz}")
        sys.exit(1)

    print(f"\n{'='*60}")
    print(f"  Classificador de fotos com/sem pessoas")
    print(f"  Pasta: {raiz}")
    print(f"  Modo: {'copiar' if copiar else 'mover'}")
    print(f"{'='*60}\n")

    print("[1/3] Carregando detectores Haar Cascade...")
    detectores = carregar_detectores()
    print(f"      {len(detectores)} detector(es) carregado(s).\n")

    print("[2/3] Criando pastas de destino...")
    destinos = criar_pastas_saida(raiz)
    for chave, caminho in destinos.items():
        print(f"      {chave:15s} → {caminho}")
    print()

    pastas_ignorar = {p.resolve() for p in destinos.values()}
    arquivos = [
        f for f in raiz.iterdir()
        if f.is_file() and f.suffix.lower() in EXTENSOES_IMAGEM
        and f.resolve().parent not in pastas_ignorar
    ]

    if not arquivos:
        print("[aviso] Nenhuma imagem encontrada na pasta raiz.")
        return

    print(f"[3/3] Processando {len(arquivos)} imagem(ns)...\n")

    contagem = {"com_pessoas": 0, "sem_pessoas": 0, "erros": 0}

    for i, arq in enumerate(arquivos, start=1):
        if verbose:
            print(f"  [{i:03d}/{len(arquivos):03d}] {arq.name}")
        else:
            print(f"\r  Processando {i}/{len(arquivos)} ...", end="", flush=True)

        resultado = tem_pessoa(str(arq), detectores, verbose=verbose)

        if resultado is None:
            categoria = "erros"
            tag = "ERRO (não lida)"
        elif resultado:
            categoria = "com_pessoas"
            tag = "COM pessoa"
        else:
            categoria = "sem_pessoas"
            tag = "SEM pessoa"

        destino_final = mover_ou_copiar(arq, destinos[categoria], copiar)
        contagem[categoria] += 1

        if verbose:
            print(f"         → {tag}  |  destino: {destino_final.name}\n")

    if not verbose:
        print()

    total = sum(contagem.values())
    print(f"\n{'='*60}")
    print("  Relatório final")
    print(f"{'='*60}")
    print(f"  Total processado : {total}")
    print(f"  Com pessoas      : {contagem['com_pessoas']}")
    print(f"  Sem pessoas      : {contagem['sem_pessoas']}")
    print(f"  Erros            : {contagem['erros']}")
    print(f"{'='*60}\n")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Classifica fotos em 'com_pessoas' e 'sem_pessoas' usando OpenCV."
    )
    parser.add_argument(
        "--pasta",
        default="/mnt/projetofotos",
        help="Pasta com as fotos a classificar (padrão: /mnt/projetofotos)",
    )
    parser.add_argument(
        "--copiar",
        action="store_true",
        help="Copia os arquivos em vez de movê-los",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Exibe detalhes de cada imagem processada",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    processar_pasta(
        pasta_raiz=args.pasta,
        copiar=args.copiar,
        verbose=args.verbose,
    )
