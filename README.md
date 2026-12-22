# projetoFotos

## Visão geral

Projeto em Python que classifica fotos automaticamente com base na presença ou
ausência de pessoas, usando visão computacional com **OpenCV (Haar Cascade)**.

O repositório já vem configurado para rodar localmente em container (**Docker Compose**
ou **Dev Container**) e funciona com o **Google Antigravity** (App, IDE, CLI ou
extensão do VS Code).

## Estrutura do projeto

- `.devcontainer/devcontainer.json` — configuração de Dev Container (portável entre Windows, macOS e Linux)
- `.devcontainer/Dockerfile` — imagem Python 3.12 com `libgl1`, `libglib2.0-0` e dependências Python
- `docker-compose.yml` — execução local em container reutilizando `.devcontainer/Dockerfile`
- `.env.example` — exemplo de configuração para apontar a pasta local de fotos (`FOTOS_DIR`)
- `fotos/` — pasta padrão para colocar fotos localmente (ignorada pelo Git via `.gitignore`, mantendo `.gitkeep`)
- `requirements.txt` — lista de dependências Python
- `code/classificar_fotos.py` — script principal para classificar fotos
- `code/classificar_fotos_helpers.py` — funções auxiliares e configuração dos detectores
- `code/test_imports_classificar_fotos.py` — teste de importação dos módulos usados

## Pré-requisitos

- **Docker** (Docker Desktop no Windows/macOS ou Docker Engine + Compose no Linux)
- **Google Antigravity** (App, IDE, CLI `agy` ou VS Code com a extensão do Antigravity)

## Como rodar localmente em container com Antigravity

Você pode escolher qualquer uma das duas formas abaixo — ambas usam o mesmo
`.devcontainer/Dockerfile` e montam o código em `/code` e as fotos em `/mnt/projetofotos`.

### Opção 1: Docker Compose (recomendado para Antigravity App / CLI / Terminal)

Funciona em qualquer sistema operacional, direto pelo terminal integrado ou pedindo
ao agente do Antigravity para executar os comandos.

1. Clone o repositório e abra a pasta no Antigravity (ou no terminal):

   ```bash
   git clone https://github.com/victorlamana/projetoFotos.git
   cd projetoFotos
   ```

2. Configure a pasta de fotos:
   - **Padrão (mais simples):** coloque as fotos dentro da pasta `./fotos/` do projeto.
   - **Pasta externa personalizada:** copie `.env.example` para `.env` e ajuste `FOTOS_DIR`:

     ```bash
     cp .env.example .env
     ```

     Exemplo no Windows (PowerShell):
     ```env
     FOTOS_DIR=D:/VSCODE-container-drive/projetofotos
     ```

     *(No Antigravity, se o modo sandbox estiver ativo, aprove a execução do `docker` fora do sandbox quando solicitado.)*

3. Construa a imagem e valide as importações:

   ```bash
   docker compose build
   docker compose run --rm app python3 code/test_imports_classificar_fotos.py
   ```

4. Execute o classificador de fotos:

   ```bash
   # Usa o comando padrão (modo --copiar, mais seguro)
   docker compose run --rm app

   # Ou passando argumentos personalizados
   docker compose run --rm app python3 code/classificar_fotos.py --pasta /mnt/projetofotos --copiar --verbose
   ```

5. Para abrir um shell interativo dentro do container:

   ```bash
   docker compose run --rm app bash
   ```

### Opção 2: Dev Container (Antigravity IDE ou VS Code com extensão Antigravity)

1. Abra o repositório no **VS Code** ou no **Antigravity IDE** (com a extensão de
   **Dev Containers** instalada).
2. Abra a paleta de comandos (`Ctrl+Shift+P` / `Cmd+Shift+P`) e selecione
   **Dev Containers: Reopen in Container**.
3. Aguarde o build e a inicialização do container.
   - O repositório é montado em `/code`.
   - A pasta `./fotos` é montada automaticamente em `/mnt/projetofotos` (funciona
     em Windows, macOS e Linux sem precisar editar o JSON).
4. Verifique se o interpretador Python está definido para `/usr/local/bin/python`
   e se o kernel Jupyter `Python (devcontainer)` foi registrado pelo `postCreateCommand`.
5. No terminal integrado (dentro de `/code`), rode os comandos diretamente:

   ```bash
   python3 code/test_imports_classificar_fotos.py
   python3 code/classificar_fotos.py --pasta /mnt/projetofotos --copiar --verbose
   ```

> **Dica:** para montar uma pasta externa específica no modo Dev Container (por
> exemplo `D:/VSCODE-container-drive/projetofotos` no Windows), altere a linha
> `source=${localWorkspaceFolder}/fotos` em `.devcontainer/devcontainer.json` —
> ou prefira a **Opção 1 (Docker Compose)** com `.env`, que não exige alterar
> arquivos versionados.

## Configuração do container e dependências

- Imagem base: `mcr.microsoft.com/devcontainers/python:3.12`
- Bibliotecas de sistema instaladas: `libgl1` e `libglib2.0-0` (necessárias para o OpenCV carregar `cv2`)
- Dependências Python (`requirements.txt`):
  - `black`
  - `pylint`
  - `pytest`
  - `pandas`
  - `numpy`
  - `opencv-python`
- Ferramentas extras instaladas no container: `ipykernel`, `debugpy`
- Extensões recomendadas no Dev Container:
  - `ms-python.python`
  - `ms-python.vscode-pylance`
  - `ms-python.black-formatter`
  - `ms-python.isort`
- Pasta de trabalho dentro do container: `/code`
- Usuário do Dev Container: `vscode`

## Comandos úteis

Dentro do container (ou prefixando com `docker compose run --rm app`):

```bash
# Testar importações do OpenCV e módulos do projeto
python3 code/test_imports_classificar_fotos.py

# Rodar testes
pytest

# Verificar formatação
black --check code/

# Rodar lint do Python
pylint code/*.py
```

## O que faz `classificar_fotos.py`

O script `code/classificar_fotos.py` classifica imagens em uma pasta com base na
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
   - rosto frontal (`haarcascade_frontalface_default.xml`)
   - rosto de perfil (`haarcascade_profileface.xml`)
   - corpo inteiro (`haarcascade_fullbody.xml`)
   - corpo superior (`haarcascade_upperbody.xml`)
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

### Exemplo de execução

```bash
python3 code/classificar_fotos.py --pasta /mnt/projetofotos --copiar --verbose
```

Parâmetros:
- `--pasta`: caminho da pasta com as fotos
- `--copiar`: copia os arquivos em vez de movê-los
- `--verbose`: exibe detalhes de cada arquivo processado
