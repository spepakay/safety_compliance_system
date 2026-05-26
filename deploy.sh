#!/bin/bash
set -e

SERVER_IP="${SERVER_IP:-192.168.29.100}"
SERVER_USER="${SERVER_USER:-saikrishna}"
SERVER_PASS="${SERVER_PASS:-123}"
HOST_PORT="${HOST_PORT:-8019}"
CONTAINER_NAME="edge-node"

SSH="sshpass -p $SERVER_PASS ssh -o StrictHostKeyChecking=no -o ConnectTimeout=10 ${SERVER_USER}@${SERVER_IP}"
SCP="sshpass -p $SERVER_PASS scp -o StrictHostKeyChecking=no -o ConnectTimeout=10"

echo "====================================================="
echo "  Deploying Edge Node"
echo "  Target : ${SERVER_USER}@${SERVER_IP}:${HOST_PORT}"
echo "====================================================="

# 1. Check SSH connectivity
echo ""
echo "[1/6] Checking SSH connection..."
$SSH "echo 'SSH OK'"

# 2. Ensure Docker is installed on the remote server
echo ""
echo "[2/6] Checking Docker on remote server..."
if ! $SSH "which docker > /dev/null 2>&1"; then
    echo "      Docker not found. Installing via get.docker.com..."
    $SSH "curl -fsSL https://get.docker.com | sh && sudo usermod -aG docker \$USER"
    echo "      Docker installed."
else
    DOCKER_VER=$($SSH "docker --version")
    echo "      Found: $DOCKER_VER"
fi

# 3. Copy edge node app to remote server
echo ""
echo "[3/6] Copying app files to remote server..."
$SSH "mkdir -p ~/edge-node/edge ~/edge-node/models ~/edge-node/configs"
$SCP -r /deploy/edge           ${SERVER_USER}@${SERVER_IP}:~/edge-node/
$SCP -r /deploy/models         ${SERVER_USER}@${SERVER_IP}:~/edge-node/
$SCP -r /deploy/configs        ${SERVER_USER}@${SERVER_IP}:~/edge-node/
$SCP    /deploy/requirements_cpu.txt ${SERVER_USER}@${SERVER_IP}:~/edge-node/
$SCP    /deploy/profiling_utils.py   ${SERVER_USER}@${SERVER_IP}:~/edge-node/
echo "      Files copied to ~/edge-node/"

# 4. Copy Dockerfile to remote build context
echo ""
echo "[4/6] Copying Dockerfile to remote server..."
$SCP /deploy/edge/Dockerfile ${SERVER_USER}@${SERVER_IP}:~/edge-node/Dockerfile
echo "      Dockerfile copied."

# 5. Build Docker image on remote server
echo ""
echo "[5/6] Building Docker image on remote server..."
$SSH "cd ~/edge-node && docker build -t ${CONTAINER_NAME} ."

# 6. Stop any existing container and run the new one
echo ""
echo "[6/6] Starting container on port ${HOST_PORT}..."
$SSH "docker stop ${CONTAINER_NAME} 2>/dev/null || true && docker rm ${CONTAINER_NAME} 2>/dev/null || true"
$SSH "mkdir -p ~/edge-node/event-clips && docker run -d --name ${CONTAINER_NAME} --restart unless-stopped -p ${HOST_PORT}:8080 -v ~/edge-node/event-clips:/tmp/event_clips ${CONTAINER_NAME}"

echo ""
echo "====================================================="
echo "  Deployed successfully!"
echo "  Edge API: http://${SERVER_IP}:${HOST_PORT}"
echo "====================================================="
