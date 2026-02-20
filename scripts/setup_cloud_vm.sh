#!/bin/bash
# Setup Cloud VM (AWS/GCP/Azure)

echo "=== Safety Compliance System - Cloud VM Setup ==="

# Update system
sudo apt-get update
sudo apt-get upgrade -y

# Install NVIDIA drivers
echo "Installing NVIDIA drivers..."
sudo apt-get install -y nvidia-driver-535 nvidia-cuda-toolkit

# Install Docker
echo "Installing Docker..."
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh
sudo usermod -aG docker $USER

# Install nvidia-docker
echo "Installing nvidia-docker..."
distribution=$(. /etc/os-release;echo $ID$VERSION_ID)
curl -s -L https://nvidia.github.io/nvidia-docker/gpgkey | sudo apt-key add -
curl -s -L https://nvidia.github.io/nvidia-docker/$distribution/nvidia-docker.list | \
    sudo tee /etc/apt/sources.list.d/nvidia-docker.list
sudo apt-get update
sudo apt-get install -y nvidia-docker2
sudo systemctl restart docker

# Build Docker image
echo "Building Docker image..."
cd ../deployment/docker
docker-compose build

echo "=== Cloud VM Setup Complete ==="
echo "To start: docker-compose up -d"
