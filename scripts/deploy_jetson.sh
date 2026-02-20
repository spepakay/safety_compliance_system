#!/bin/bash
# Deploy Safety Compliance System on NVIDIA Jetson

set -e

echo "=== Safety Compliance System - Jetson Deployment ==="

# Check if running on Jetson
if ! grep -q "NVIDIA Jetson" /proc/device-tree/model 2>/dev/null; then
    echo "Warning: This script is intended for NVIDIA Jetson devices"
fi

# Install system dependencies
echo "Installing system dependencies..."
sudo apt-get update
sudo apt-get install -y \
    python3-pip \
    python3-dev \
    libopencv-dev \
    python3-opencv \
    libhdf5-serial-dev \
    hdf5-tools \
    libhdf5-dev \
    zlib1g-dev \
    zip \
    libjpeg8-dev \
    liblapack-dev \
    libblas-dev \
    gfortran

# Install PyTorch for Jetson
echo "Installing PyTorch for Jetson..."
wget https://nvidia.box.com/shared/static/mp164asf3sceb570wvjsrezk1p4ftj8t.whl -O torch-2.0.0-cp38-cp38-linux_aarch64.whl
pip3 install torch-2.0.0-cp38-cp38-linux_aarch64.whl

# Install torchvision
sudo apt-get install -y libjpeg-dev zlib1g-dev libpython3-dev libavcodec-dev libavformat-dev libswscale-dev
git clone --branch v0.15.1 https://github.com/pytorch/vision torchvision
cd torchvision && python3 setup.py install && cd ..

# Install other dependencies
echo "Installing Python dependencies..."
pip3 install -r requirements.txt

# Setup directories
echo "Creating directories..."
sudo mkdir -p /var/lib/safety_compliance/{models,alerts,logs}
sudo mkdir -p /etc/safety_compliance/certs

# Copy configuration
echo "Copying configuration..."
sudo cp configs/edge_config.yaml /etc/safety_compliance/config.yaml

# Setup systemd service
echo "Setting up systemd service..."
sudo tee /etc/systemd/system/safety-compliance.service << EOF
[Unit]
Description=Safety Compliance System
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/opt/safety_compliance
ExecStart=/usr/bin/python3 /opt/safety_compliance/edge_agent/main.py --config /etc/safety_compliance/config.yaml
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

# Enable and start service
sudo systemctl daemon-reload
sudo systemctl enable safety-compliance
sudo systemctl start safety-compliance

echo "=== Deployment Complete ==="
echo "Service status:"
sudo systemctl status safety-compliance
