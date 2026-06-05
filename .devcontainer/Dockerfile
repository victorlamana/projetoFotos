# See https://aka.ms/devcontainer/containers for more information.
FROM mcr.microsoft.com/devcontainers/python:3.12

# Install dependencies and common Python dev tools.
COPY requirements.txt /tmp/requirements.txt
RUN apt-get update -y \
    && apt-get install -y libgl1 \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --upgrade pip \
    && pip install -r /tmp/requirements.txt \
    && pip install black pylint pytest ipykernel debugpy \
    && rm /tmp/requirements.txt
