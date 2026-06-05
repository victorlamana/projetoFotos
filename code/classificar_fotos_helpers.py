"""
Módulo de apoio para classificar fotos com OpenCV Haar Cascade.
Contém constantes e funções auxiliares usadas pelo script principal.
"""

import os
import shutil
from pathlib import Path

import cv2


# ---------------------------------------------------------------------------
# Configurações dos detectores
# ---------------------------------------------------------------------------

# Cada entrada é (nome_legível, arquivo_xml, escala, vizinhos_mínimos)
#   - escala (scaleFactor): define o quanto a janela de detecção é reduzida a
#     cada passagem no algoritmo. Valores mais baixos detectam objetos menores
#     e tornam a busca mais lenta.
#   - vizinhos_mínimos (minNeighbors): quantas detecções vizinhas são necessárias
#     para considerar uma região como válida. Valores maiores reduzem falsos
#     positivos, mas podem perder detecções fracas.
#
# Esses parâmetros podem ser ajustados para alterar o comportamento do modelo
# sem precisar trocar o classificador Haar Cascade.
DETECTORES_CONFIG = [
    ("Rosto frontal",  "haarcascade_frontalface_default.xml", 1.1, 5),
    ("Rosto de perfil","haarcascade_profileface.xml",         1.1, 5),
    ("Corpo inteiro",  "haarcascade_fullbody.xml",            1.05, 3),
    ("Corpo superior", "haarcascade_upperbody.xml",           1.1, 3),
]

# Extensões de imagem aceitas
EXTENSOES_IMAGEM = {".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif", ".webp"}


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
        regioes, _, _ = clf.detectMultiScale3(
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
