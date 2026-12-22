# See https://aka.ms/devcontainer/containers for more information.
FROM mcr.microsoft.com/devcontainers/python:3.12

# System libraries required by OpenCV
RUN apt-get update -y \
    && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies and notebook/debug tooling
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r /tmp/requirements.txt \
    && pip install --no-cache-dir ipykernel debugpy \
    && rm /tmp/requirements.txt

WORKDIR /code
