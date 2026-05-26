FROM nvidia/cuda:12.8.1-cudnn-runtime-ubuntu22.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
    python3.10 \
    python3.10-dev \
    python3-pip \
    python3.10-distutils \
    libgl1 \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender-dev \
    build-essential \
    g++ \
    gcc \
    libx264-dev \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# Make python3.10 the default python/pip
RUN update-alternatives --install /usr/bin/python3 python3 /usr/bin/python3.10 1 \
 && update-alternatives --install /usr/bin/python  python  /usr/bin/python3.10 1 \
 && update-alternatives --install /usr/bin/pip     pip     /usr/bin/pip3       1

WORKDIR /app

COPY requirements_cpu.txt .
RUN pip install --upgrade pip
RUN pip install --no-cache-dir Cython "numpy>=1.24.3,<2.0"
RUN pip install --no-cache-dir "lapx>=0.5.2"
RUN pip install --no-cache-dir --no-build-isolation cython-bbox==0.1.3

# Install CUDA-enabled PyTorch (cu128, compatible with CUDA 12.8 runtime and CUDA 13.0 drivers)
# BEFORE requirements_cpu.txt so no conflicting CPU/wrong-CUDA wheels are pulled in
RUN pip install --no-cache-dir \
    "torch==2.7.0+cu128" \
    "torchvision==0.22.0+cu128" \
    --index-url https://download.pytorch.org/whl/cu128

RUN pip install --no-cache-dir -r requirements_cpu.txt

COPY edge/            ./edge/
COPY models/          ./models/
COPY configs/         ./configs/
COPY profiling_utils.py .

EXPOSE 8080

# Set det_device: "cuda" in pipeline settings to enable GPU inference
CMD ["python", "-m", "edge.app.edge_server"]
