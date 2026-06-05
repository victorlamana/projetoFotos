"""
classificar_fotos.py
====================
Classifica fotos em uma pasta de acordo com a presença de pessoas,
usando detectores Haar Cascade do OpenCV.

Haar Cascade é uma técnica clássica de visão computacional que usa
modelos pré-treinados em arquivos XML. O OpenCV fornece vários desses
classificadores para encontrar rostos, perfis e corpos em imagens.

Estrutura de saída
------------------
/mnt/projetofotos/
├── com_pessoas/   → fotos onde pelo menos um detector encontrou uma pessoa
├── sem_pessoas/   → fotos onde nenhum detector encontrou pessoa
└── erros/         → arquivos que não puderam ser lidos como imagem

Uso
---
    python3 classificar_fotos.py [--pasta <caminho>] [--copiar] [--verbose]

Argumentos opcionais
--------------------
--pasta    Caminho da pasta com as fotos (padrão: /mnt/projetofotos)
--copiar   Copia os arquivos em vez de mover (padrão: mover)
--verbose  Exibe detalhes de cada arquivo processado

Dependências
------------
    pip install opencv-python
"""

import cv2
import os
import shutil
import argparse
import sys
from pathlib import Path


# ---------------------------------------------------------------------------
# Configurações dos detectores
# ---------------------------------------------------------------------------

# Cada entrada é (nome_legível, arquivo_xml, escala, vizinhos_mínimos)
#   - escala (scaleFactor): define o quanto a janela de detecção é reduzida a
#     cada passagem no algoritmo. Valores menores detectam objetos de diferentes
#     tamanhos, mas tornam a busca mais lenta.
#   - vizinhos_mínimos (minNeighbors): quantas detecções vizinhas são necessárias
#     para considerar um resultado como válido. Valores maiores diminuem falsos
#     positivos e tornam a detecção mais rígida.
#
# Ajustar esses parâmetros é uma forma simples de parametrizar o modelo.
# Por exemplo, para detectar rostos pequenos ou imagens mais detalhadas, use
# um scaleFactor mais baixo ou um minNeighbors menor.
DETECTORES_CONFIG = [
    ("Rosto frontal",  "haarcascade_frontalface_default.xml", 1.1, 5),
    ("Rosto de perfil","haarcascade_profileface.xml",         1.1, 5),
    ("Corpo inteiro",  "haarcascade_fullbody.xml",            1.05, 3),
    ("Corpo superior", "haarcascade_upperbody.xml",           1.1, 3),
]

# Extensões de imagem aceitas
EXTENSOES_IMAGEM = {".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif", ".webp"}


# ---------------------------------------------------------------------------
# Funções auxiliares
# ---------------------------------------------------------------------------

def carregar_detectores() -> list[tuple[str, cv2.CascadeClassifier]]:
    """
    Carrega os classificadores Haar Cascade do OpenCV.

    Haar Cascade é uma técnica clássica de visão computacional que usa
    padrões pré-treinados para detectar formas como rostos e corpos.
    Esses padrões são armazenados em arquivos XML e fazem parte do OpenCV.

    Retorna uma lista de tuplas (nome, classificador).
    Lança RuntimeError se nenhum classificador puder ser carregado.
    """
    pasta_xml = cv2.data.haarcascades
    detectores = []

    for nome, arquivo, *_ in DETECTORES_CONFIG:
        caminho = os.path.join(pasta_xml, arquivo)
        if not os.path.isfile(caminho):
            print(f"  [aviso] Arquivo não encontrado: {caminho}")
            continue
        clf = cv2.CascadeClassifier(caminho)
        if clf.empty():
            print(f"  [aviso] Falha ao carregar: {caminho}")
            continue
        detectores.append((nome, clf))

    if not detectores:
        raise RuntimeError(
            "Nenhum classificador Haar Cascade pôde ser carregado. "
            "Verifique a instalação do opencv-python."
        )
    return detectores


def tem_pessoa(caminho_imagem: str,
               detectores: list[tuple[str, cv2.CascadeClassifier]],
               verbose: bool = False) -> bool | None:
    """
    Decide se uma imagem contém pelo menos uma pessoa.

    Parâmetros
    ----------
    caminho_imagem : str
        Caminho completo do arquivo de imagem.
    detectores : list
        Lista de (nome, CascadeClassifier) retornada por `carregar_detectores`.
    verbose : bool
        Se True, imprime detalhes de cada detector.

    Retorna
    -------
    True   → pessoa detectada
    False  → nenhuma pessoa detectada
    None   → imagem não pôde ser lida
    """
    img = cv2.imread(caminho_imagem)
    if img is None:
        return None  # arquivo corrompido ou formato não suportado

    # Converte para escala de cinza porque os classificadores Haar Cascade
    # trabalham com intensidade de pixels e não com cores.
    cinza = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # Equaliza o histograma para tornar contraste mais uniforme. Isso pode ajudar
    # a detectar objetos em imagens escuras ou muito claras.
    cinza = cv2.equalizeHist(cinza)

    for (nome, clf), (_, _, escala, vizinhos) in zip(detectores, DETECTORES_CONFIG):
        # detectMultiScale3 retorna caixas, níveis de rejeição e pesos.
        # O parâmetro scaleFactor controla a escala das janelas de busca.
        # O parâmetro minNeighbors controla quantas janelas sobrepostas são
        # necessárias para confirmar uma detecção.
        # minSize define o menor tamanho de objeto que será considerado.
        regioes, _, pesos = clf.detectMultiScale3(
            cinza,
            scaleFactor=escala,
            minNeighbors=vizinhos,
            minSize=(30, 30),
            flags=cv2.CASCADE_SCALE_IMAGE,
            outputRejectLevels=True,
        )

        encontrou = len(regioes) > 0
        if verbose:
            if encontrou:
                print(f"      [{nome}] {len(regioes)} detecção(ões)")
            else:
                print(f"      [{nome}] nenhuma detecção")

        if encontrou:
            return True  # Basta um detector confirmar → encerra cedo

    return False


def criar_pastas_saida(pasta_raiz: Path) -> dict[str, Path]:
    """
    Cria (se necessário) as subpastas de destino.

    Retorna um dicionário com as chaves 'com_pessoas', 'sem_pessoas', 'erros'.
    """
    destinos = {
        "com_pessoas":  pasta_raiz / "output/com_pessoas",
        "sem_pessoas":  pasta_raiz / "output/sem_pessoas",
        "erros":        pasta_raiz / "output/erros",
    }
    for pasta in destinos.values():
        pasta.mkdir(parents=True, exist_ok=True)
    return destinos


def mover_ou_copiar(origem: Path, destino_pasta: Path, copiar: bool) -> Path:
    """
    Move ou copia `origem` para `destino_pasta`, evitando sobrescrever
    arquivos existentes (adiciona sufixo numérico se necessário).

    Retorna o caminho final do arquivo.
    """
    destino = destino_pasta / origem.name

    # Resolve conflitos de nome
    if destino.exists():
        base = origem.stem
        ext  = origem.suffix
        contador = 1
        while destino.exists():
            destino = destino_pasta / f"{base}_{contador}{ext}"
            contador += 1

    if copiar:
        shutil.copy2(str(origem), str(destino))
    else:
        shutil.move(str(origem), str(destino))

    return destino


# ---------------------------------------------------------------------------
# Fluxo principal
# ---------------------------------------------------------------------------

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

    # Carrega os classificadores
    print("[1/3] Carregando detectores Haar Cascade...")
    detectores = carregar_detectores()
    print(f"      {len(detectores)} detector(es) carregado(s).\n")

    # Cria as pastas de destino
    print("[2/3] Criando pastas de destino...")
    destinos = criar_pastas_saida(raiz)
    for chave, caminho in destinos.items():
        print(f"      {chave:15s} → {caminho}")
    print()

    # Lista apenas arquivos de imagem que estão diretamente na raiz
    # (não entra nas subpastas criadas acima para evitar processar duas vezes)
    pastas_ignorar = {p.resolve() for p in destinos.values()}
    arquivos = [
        f for f in raiz.iterdir()
        if f.is_file() and f.suffix.lower() in EXTENSOES_IMAGEM
        and f.resolve().parent not in pastas_ignorar
    ]

    if not arquivos:
        print("[aviso] Nenhuma imagem encontrada na pasta raiz.")
        return

    # O script processa apenas arquivos de imagem na pasta raiz, e ignora as
    # subpastas de saída criadas pelo próprio processo. Isso evita que uma
    # imagem já movida seja processada novamente em outra execução.
    print(f"[3/3] Processando {len(arquivos)} imagem(ns)...\n")

    contagem = {"com_pessoas": 0, "sem_pessoas": 0, "erros": 0}

    for i, arq in enumerate(arquivos, start=1):
        if verbose:
            print(f"  [{i:03d}/{len(arquivos):03d}] {arq.name}")
        else:
            # Progresso simples em linha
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
        print()  # quebra de linha após o progresso

    # Relatório final
    total = sum(contagem.values())
    print(f"\n{'='*60}")
    print("  Relatório final")
    print(f"{'='*60}")
    print(f"  Total processado : {total}")
    print(f"  Com pessoas      : {contagem['com_pessoas']}")
    print(f"  Sem pessoas      : {contagem['sem_pessoas']}")
    print(f"  Erros            : {contagem['erros']}")
    print(f"{'='*60}\n")


# ---------------------------------------------------------------------------
# Entrada de linha de comando
# ---------------------------------------------------------------------------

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