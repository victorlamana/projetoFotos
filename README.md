# Project Workspace

## Overview

This repository includes a Visual Studio Code devcontainer setup for Python development.
The container is configured in `.devcontainer/devcontainer.json` and built from `.devcontainer/Dockerfile`.

## Devcontainer Configuration

- Base image: `mcr.microsoft.com/devcontainers/python:3.12`
- Installed tools inside the container image:
  - `black`
  - `pylint`
  - `pytest`
  - `ipykernel`
  - `debugpy`
- VS Code extensions enabled in the container:
  - `ms-python.python`
  - `ms-python.vscode-pylance`
  - `ms-python.black-formatter`
  - `ms-python.isort`
  - `ms-python.flake8`
- Workspace folder inside container: `/code`
- Remote user: `vscode`

## Python Dependencies

The repository uses `requirements.txt` to declare Python dependencies:

- `black`
- `pylint`
- `pytest`
- `pandas`

Dependencies are installed during the Docker image build from `.devcontainer/Dockerfile`.

## Post-create setup

After the container is created, the devcontainer runs:

```bash
python -m ipykernel install --name devcontainer --display-name "Python (devcontainer)"
```

This registers the Jupyter kernel in the container.

## Project Layout

- `requirements.txt` — Python dependency list
- `code/hello.py` — example Python script
- `code/test.ipynb` — example notebook
- `code/classificar_fotos.py` — script principal para classificar fotos
- `code/classificar_fotos_helpers.py` — funções de apoio, configuração de detectores e utilitários

O script principal importa o módulo de apoio para manter o código organizado.

The `code` directory is part of the repository root and is available inside the container at `/code/code`.

## Recommended Workflow

1. Open the repository in VS Code.
2. Use the command palette and select **Remote-Containers: Reopen in Container** (or **Dev Containers: Reopen in Container**).
3. Wait for the container to build and start.
4. Confirm the Python interpreter is set to `/usr/local/bin/python` and the kernel `Python (devcontainer)` is available.
5. Use the terminal inside VS Code to run tests or commands from `/code`.

## Optional Host-Specific Mount

The devcontainer also configures an additional Windows-specific mount:

```json
"mounts": [
  "source=D:\\VSCODE-container-drive\\projetofotos,target=/mnt/projetofotos,type=bind,consistency=cached"
]
```

This mount requires Docker access to the `D:` drive and is optional.

## Useful Commands

```bash
# Install dependencies manually in the container
python -m pip install -r requirements.txt

# Run tests
pytest

# Check formatting
black --check .

# Run linting
pylint **/*.py
```

## O que faz `classificar_fotos.py`

Este script percorre uma pasta de fotos e separa cada imagem em duas pastas diferentes:
- `people`: quando a imagem tem uma pessoa
- `no_people`: quando a imagem não tem pessoa

### Passo a passo para quem é leigo

1. **Abrir o terminal no VS Code**
   - Use o terminal integrado do container.
   - Certifique-se de estar na pasta `/code`.

2. **Executar o script**
   - O comando é:
     ```bash
     python3 /code/code/classificar_fotos.py --pasta /mnt/projetofotos
     ```
   - `--pasta /mnt/projetofotos` diz onde estão as fotos que você quer classificar.

3. **O que o script faz internamente**
   - Ele começa lendo todas as imagens dentro da pasta indicada.
   - Cria duas pastas de saída dentro da mesma pasta:
     - `/mnt/projetofotos/people`
     - `/mnt/projetofotos/no_people`
   - Para cada imagem, ele tenta identificar se há uma pessoa nela.
   - Se detectar uma pessoa, a imagem vai para `people`.
   - Caso contrário, a imagem vai para `no_people`.

4. **Como ele detecta pessoas**
   - Primeiro, tenta usar um modelo de inteligência artificial chamado `MobileNet-SSD`.
   - Esse modelo é baixado automaticamente, se ainda não estiver no sistema.
   - Se esse modelo não funcionar, o script usa um método alternativo chamado `HOG`.
   - O importante é: ele tenta primeiro a melhor opção e depois usa uma segunda forma quando necessário.

5. **O que acontece se a imagem não puder ser lida**
   - O script pula a imagem e mostra uma mensagem.
   - Assim ele não para no meio do trabalho.

6. **O resultado final**
   - No final, ele mostra quantas fotos foram processadas.
   - Também mostra quantas imagens foram movidas para `people` e quantas foram movidas para `no_people`.

### Observações importantes

- Essa ferramenta não apaga as fotos originais, ela apenas as move para outra pasta.
- É preciso ter as bibliotecas Python instaladas (`opencv-python`, `numpy`, `pandas`, etc.).
- Se a pasta `/mnt/projetofotos` não existir, o script avisa e para.

### Por que isso pode ser útil

- Organizar fotos automaticamente.
- Separar imagens que precisam de revisão manual.
- Preparar um conjunto de fotos com pessoas para usar em outros sistemas.
