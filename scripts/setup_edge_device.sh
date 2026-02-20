#!/bin/bash
# Setup Edge Device (Jetson/RTX)

echo "=== Safety Compliance System - Edge Device Setup ==="

# Detect device type
if [ -f "/etc/nv_tegra_release" ]; then
    DEVICE="jetson"
    echo "Detected: NVIDIA Jetson"
else
    DEVICE="rtx"
    echo "Detected: NVIDIA RTX GPU"
fi

# Install system dependencies
echo "Installing system dependencies..."
sudo apt-get update
sudo apt-get install -y \
    python3-pip \
    python3-dev \
    libopencv-dev \
    ffmpeg \
    mongodb

# Create conda environment
echo "Creating conda environment..."
conda env create -f ../environment.yml
conda activate safety_system

# Install package
echo "Installing safety_system package..."
pip install -e ..

# Download models
echo "Downloading pre-trained models..."
python download_models.py

# Setup MongoDB
echo "Setting up MongoDB..."
sudo systemctl start mongodb
sudo systemctl enable mongodb

# Create directories
echo "Creating directories..."
mkdir -p ../data/{videos,alerts,cache}
mkdir -p ../logs

echo "=== Edge Device Setup Complete ==="
echo "To start the system: python -m safety_system.main --config ../configs/edge_config.yaml"
