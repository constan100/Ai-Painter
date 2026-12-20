# Runtime for the unmodified Hydrogen Brush checkout on Windows via Docker Desktop.
# Upstream hard-codes macOS Homebrew paths; the symlinks below satisfy those paths
# with the Debian libmypaint and mypaint-brushes packages.
FROM python:3.12-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    LD_LIBRARY_PATH=/opt/homebrew/opt/libmypaint/lib

RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        ca-certificates \
        gcc \
        g++ \
        libglib2.0-dev \
        libjson-c-dev \
        libmypaint-dev \
        mypaint-brushes \
        pkg-config \
    && rm -rf /var/lib/apt/lists/*

RUN python -m pip install --no-cache-dir \
        "fastapi>=0.115.0" \
        "uvicorn[standard]>=0.32.0" \
        "python-multipart>=0.0.12" \
        "pillow>=10.4.0" \
        "numpy>=1.26.0" \
        "pyyaml>=6.0.2" \
        "opencv-python-headless>=4.10.0" \
        "scipy>=1.13.0" \
        "scikit-image>=0.24.0" \
        "pytest>=8.0"

RUN set -eux; \
    mkdir -p /opt/homebrew/opt/libmypaint/lib \
             /opt/homebrew/opt/mypaint-brushes/share/mypaint-data/2.0; \
    test -e /usr/lib/x86_64-linux-gnu/libmypaint-1.5.so.1; \
    test -d /usr/share/mypaint-data/2.0/brushes; \
    ln -sf /usr/lib/x86_64-linux-gnu/libmypaint-1.5.so.1 \
        /opt/homebrew/opt/libmypaint/lib/libmypaint.dylib; \
    ln -sfn /usr/share/mypaint-data/2.0/brushes \
        /opt/homebrew/opt/mypaint-brushes/share/mypaint-data/2.0/brushes

WORKDIR /workspace/hydrogen-brush-public
