# Python Dev Container Setup

This workspace includes a simple Python development container configuration with a mounted folder from your Windows host.

## Files created

- `.devcontainer/Dockerfile`
  - Defines the container image based on `mcr.microsoft.com/devcontainers/python:3.12`.
  - Upgrades `pip` and installs development tools: `black`, `pylint`, and `pytest`.

- `.devcontainer/devcontainer.json`
  - Configures VS Code to open this workspace inside the dev container.
  - Installs recommended VS Code extensions for Python development.
  - Sets the default Python interpreter and linting/formatting settings.
  - Mounts the host folder `D:\VSCODE-container-drive\projetofotos` into the container at `/mnt/projetofotos`.
  - Runs `pip install -r requirements.txt` after the container is created.

- `requirements.txt`
  - Lists Python dependencies installed in the container: `black`, `pylint`, and `pytest`.
  - Keeps dependency installation consistent with the Dockerfile.

- `hello.py`
  - A simple Python script to verify the container environment.
  - Prints a hello message when executed.

## How to use

1. Open this workspace in VS Code.
2. Open the command palette and run one of these commands:
   - `Dev Containers: Reopen in Container`
   - `Dev Containers: Reopen Folder in Container`
   - `Remote-Containers: Reopen in Container` (older extension name)

   If you don't see any of these commands, install the `Dev Containers` extension from the VS Code marketplace.
3. After the container builds and starts, run the sample file:

```bash
python hello.py
```

4. The shared host directory is available at `/mnt/projetofotos` inside the container.

## Notes

- If the container fails to mount the host folder, make sure the Windows path exists and that Docker has access to the drive.
- You can add more dependencies to `requirements.txt` and rebuild the container if needed.
