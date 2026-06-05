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
