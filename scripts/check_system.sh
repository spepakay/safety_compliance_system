#!/bin/bash
# Check system requirements and dependencies

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

echo -e "${BLUE}=========================================="
echo "Safety Compliance System - System Check"
echo -e "==========================================${NC}"
echo ""

# Function to check command
check_command() {
    if command -v "$1" &> /dev/null; then
        echo -e "${GREEN}✓${NC} $2"
        return 0
    else
        echo -e "${RED}✗${NC} $2"
        return 1
    fi
}

# Function to check Python package
check_python_package() {
    if python -c "import $1" &> /dev/null; then
        VERSION=$(python -c "import $1; print($1.__version__)" 2>/dev/null || echo "unknown")
        echo -e "${GREEN}✓${NC} $2 (version: $VERSION)"
        return 0
    else
        echo -e "${RED}✗${NC} $2"
        return 1
    fi
}

# System commands
echo "System Commands:"
check_command "python" "Python"
check_command "conda" "Conda"
check_command "mongod" "MongoDB"
check_command "ffmpeg" "FFmpeg"
check_command "git" "Git"
echo ""

# Python version
echo "Python Version:"
if command -v python &> /dev/null; then
    PYTHON_VERSION=$(python --version)
    echo -e "${GREEN}✓${NC} $PYTHON_VERSION"
else
    echo -e "${RED}✗${NC} Python not found"
fi
echo ""

# Conda environment
echo "Conda Environment:"
if [[ "$CONDA_DEFAULT_ENV" == "safety_system" ]]; then
    echo -e "${GREEN}✓${NC} safety_system environment activated"
else
    echo -e "${YELLOW}⚠${NC} safety_system environment not activated"
    echo "  Run: conda activate safety_system"
fi
echo ""

# Python packages
echo "Python Packages:"
check_python_package "torch" "PyTorch"
check_python_package "torchvision" "TorchVision"
check_python_package "cv2" "OpenCV"
check_python_package "numpy" "NumPy"
check_python_package "ultralytics" "Ultralytics"
check_python_package "pymongo" "PyMongo"
check_python_package "aiohttp" "aiohttp"
check_python_package "yaml" "PyYAML"
check_python_package "pytest" "pytest"
echo ""

# CUDA
echo "CUDA Status:"
if python -c "import torch; exit(0 if torch.cuda.is_available() else 1)" 2>/dev/null; then
    CUDA_VERSION=$(python -c "import torch; print(torch.version.cuda)")
    GPU_COUNT=$(python -c "import torch; print(torch.cuda.device_count())")
    GPU_NAME=$(python -c "import torch; print(torch.cuda.get_device_name(0))" 2>/dev/null || echo "unknown")
    echo -e "${GREEN}✓${NC} CUDA available"
    echo "  CUDA version: $CUDA_VERSION"
    echo "  GPU count: $GPU_COUNT"
    echo "  GPU name: $GPU_NAME"
else
    echo -e "${YELLOW}⚠${NC} CUDA not available (CPU mode will be used)"
fi
echo ""

# MongoDB status
echo "MongoDB Status:"
if pgrep -x "mongod" > /dev/null; then
    echo -e "${GREEN}✓${NC} MongoDB is running"
    MONGO_VERSION=$(mongod --version 2>/dev/null | grep "db version" | head -n 1)
    echo "  $MONGO_VERSION"
else
    echo -e "${YELLOW}⚠${NC} MongoDB is not running"
    echo "  Start with: sudo systemctl start mongod"
fi
echo ""

# Directory structure
echo "Directory Structure:"
REQUIRED_DIRS=(
    "src/safety_system"
    "configs"
    "models/checkpoints"
    "tests"
    "scripts"
)

for dir in "${REQUIRED_DIRS[@]}"; do
    if [ -d "$dir" ]; then
        echo -e "${GREEN}✓${NC} $dir/"
    else
        echo -e "${RED}✗${NC} $dir/ (missing)"
    fi
done
echo ""

# Config files
echo "Configuration Files:"
REQUIRED_CONFIGS=(
    "configs/system_config.yaml"
    "configs/edge_config.yaml"
    "environment.yml"
    "requirements.txt"
)

for config in "${REQUIRED_CONFIGS[@]}"; do
    if [ -f "$config" ]; then
        echo -e "${GREEN}✓${NC} $config"
    else
        echo -e "${RED}✗${NC} $config (missing)"
    fi
done
echo ""

# Model files
echo "Model Files:"
MODEL_DIR="models/checkpoints"
if [ -d "$MODEL_DIR" ]; then
    MODEL_COUNT=$(find "$MODEL_DIR" -name "*.pt" -o -name "*.pth" | wc -l)
    echo "  Found $MODEL_COUNT model file(s) in $MODEL_DIR"

    EXPECTED_MODELS=("yolov8n.pt" "ppe_detector.pt" "smoke_fire_detector.pt" "action_recognizer.pt")
    for model in "${EXPECTED_MODELS[@]}"; do
        if [ -f "$MODEL_DIR/$model" ]; then
            SIZE=$(du -h "$MODEL_DIR/$model" | cut -f1)
            echo -e "  ${GREEN}✓${NC} $model ($SIZE)"
        else
            echo -e "  ${YELLOW}⚠${NC} $model (not found)"
        fi
    done
else
    echo -e "${RED}✗${NC} Model directory not found"
fi
echo ""

# Disk space
echo "Disk Space:"
DISK_USAGE=$(df -h . | tail -1 | awk '{print $5}')
DISK_AVAIL=$(df -h . | tail -1 | awk '{print $4}')
echo "  Available: $DISK_AVAIL"
echo "  Usage: $DISK_USAGE"
echo ""

# Memory
echo "Memory:"
if command -v free &> /dev/null; then
    TOTAL_MEM=$(free -h | grep "^Mem:" | awk '{print $2}')
    AVAIL_MEM=$(free -h | grep "^Mem:" | awk '{print $7}')
    echo "  Total: $TOTAL_MEM"
    echo "  Available: $AVAIL_MEM"
else
    echo "  (free command not available)"
fi
echo ""

# Summary
echo -e "${BLUE}=========================================="
echo "Summary"
echo -e "==========================================${NC}"
echo ""
echo "Next steps:"
echo "1. If packages are missing: conda activate safety_system && pip install -e ."
echo "2. If MongoDB is not running: sudo systemctl start mongod"
echo "3. If models are missing: python scripts/download_models.py"
echo "4. To start system: ./scripts/start_system.sh"
echo ""
