Devcontainer setup

- Build and open in VS Code: Remote-Containers: Reopen in Container
- The devcontainer uses the Dockerfile at `.devcontainer/Dockerfile` (Python 3.12)
-- Installed tools: black, pylint, pytest, ipykernel, debugpy
-- The workspace is mounted into the container at `/workspace`
-- The additional host folder is mounted at `/mnt/projetofotos` (source: D:\\VSCODE-container-drive\\projetofotos)
-- To install Python deps inside the container (already run on create): `pip install -r requirements.txt`
-- The devcontainer registers an IPython kernel named `Python (devcontainer)` during creation. To run notebooks inside VS Code, open the `.ipynb` file and select the `Python (devcontainer)` kernel from the kernel picker in the top-right of the notebook editor.

Notes:
- Ensure Docker Desktop has access to the `D:` drive and the path exists.
- If the mount fails on Windows, enable drive sharing in Docker settings or use a path under your user directory.
