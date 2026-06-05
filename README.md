# Workspace do Projeto

## Visão geral

Este repositório contém uma configuração de Dev Container para
Visual Studio Code com desenvolvimento em Python.
O container é configurado em `.devcontainer/devcontainer.json` e construído a
partir de `.devcontainer/Dockerfile`.

## Configuração do Dev Container

- Imagem base: `mcr.microsoft.com/devcontainers/python:3.12`
- Ferramentas instaladas na imagem:
  - `black`
  - `pylint`
  - `pytest`
  - `ipykernel`
  - `debugpy`
- Extensões do VS Code ativadas no container:
  - `ms-python.python`
  - `ms-python.vscode-pylance`
  - `ms-python.black-formatter`
  - `ms-python.isort`
- Pasta de trabalho dentro do container: `/code`
- Usuário do container: `vscode`

## Dependências Python

As dependências Python do projeto estão em `requirements.txt`:

- `black`
- `pylint`
- `pytest`
- `pandas`
- `numpy`
- `opencv-python`

O build do container também instala a biblioteca de sistema `libgl1` para
que o OpenCV consiga carregar `cv2` corretamente.

## Pós-criação do container

Após criar o container, é executado:

```bash
python -m ipykernel install --name devcontainer --display-name "Python (devcontainer)"
```

Isso registra o kernel Jupyter no container.

## Estrutura do projeto

- `requirements.txt` — lista de dependências Python
- `code/hello.py` — script Python de exemplo
- `code/test.ipynb` — notebook de exemplo
- `code/classificar_fotos.py` — script principal para classificar fotos
- `code/classificar_fotos_helpers.py` — funções auxiliares e configuração dos detectores
- `code/test_imports_classificar_fotos.py` — teste de importação dos módulos usados

O diretório `code` está disponível dentro do container em `/code/code`.

## Fluxo recomendado

1. Abra o repositório no VS Code.
2. Use a paleta de comandos e selecione **Remote-Containers: Reopen in Container**
   (ou **Dev Containers: Reopen in Container**).
3. Aguarde o build e a inicialização do container.
4. Verifique se o interpretador Python está definido para `/usr/local/bin/python`
   e se o kernel `Python (devcontainer)` está disponível.
5. Use o terminal integrado do VS Code para rodar comandos a partir de `/code`.

## Montagem opcional de host

O devcontainer também configura uma montagem opcional para Windows, onde voce apontar para o seu folder local onde estao as fotos a serem processadas:

```json
"mounts": [
  "source=D:\\VSCODE-container-drive\\projetofotos,target=/mnt/projetofotos,type=bind,consistency=cached"
]
```

Essa montagem exige acesso do Docker ao drive que você apontar, nesse caso o `D:`.

## Comandos úteis

```bash
# Instalar dependências manualmente no container
python -m pip install -r requirements.txt

# Rodar teste de importação
python3 /code/code/test_imports_classificar_fotos.py

# Rodar testes
pytest

# Verificar formatação
black --check .

# Rodar lint do Python
pylint **/*.py
```

## O que faz `classificar_fotos.py`

O script `code/classificar_fotos.py` classifica imagens em uma pasta com base em
presença ou ausência de pessoas.

Ele utiliza o módulo `code/classificar_fotos_helpers.py` para:
- carregar vários detectores Haar Cascade do OpenCV
- analisar cada imagem
- decidir se há pessoa ou não
- criar pastas de saída
- mover ou copiar os arquivos

### Como o classificador funciona

1. O script recebe a pasta de origem com as fotos.
2. Ele carrega detectores pré-treinados do OpenCV para:
   - rosto frontal
   - rosto de perfil
   - corpo inteiro
   - corpo superior
3. Cada imagem é convertida para escala de cinza.
4. O histograma da imagem é equalizado para melhorar a detecção em fotos
   escuras ou claras.
5. O script aplica cada detector em sequência.
6. Se qualquer detector encontrar um objeto válido, a imagem é marcada como
   "com pessoa".
7. Caso nenhum detector detecte pessoa, a imagem é marcada como "sem pessoa".

### Para onde as fotos vão

O script cria subpastas de saída dentro da pasta de origem:
- `output/com_pessoas` — imagens com pessoas
- `output/sem_pessoas` — imagens sem pessoas
- `output/erros` — arquivos que não puderam ser lidos como imagem

### Por que isso é útil

- Organiza fotos automaticamente.
- Ajuda a separar imagens para revisão manual.
- Prepara fotos com pessoas para sistemas de análise ou uso posterior.

### Exemplo de execução

```bash
python3 /code/code/classificar_fotos.py --pasta /mnt/projetofotos --copiar
```

No exemplo acima:
- `--pasta` indica a pasta com as fotos
- `--copiar` faz cópia em vez de mover os arquivos
- `--verbose` pode ser usado para ver mais detalhes
