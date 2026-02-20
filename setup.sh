#!/bin/bash
# Setup script for Safety Compliance System

set -e  # Exit on error

echo "=========================================="
echo "Safety Compliance System - Setup"
echo "=========================================="
echo ""

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Check if conda is installed
if ! command -v conda &> /dev/null; then
    echo -e "${RED}Error: Conda is not installed${NC}"
    echo "Please install Miniconda or Anaconda first:"
    echo "https://docs.conda.io/en/latest/miniconda.html"
    exit 1
fi

echo -e "${GREEN}✓ Conda found${NC}"

# Check if environment already exists
ENV_NAME="safety_system"
if conda env list | grep -q "^${ENV_NAME} "; then
    echo -e "${YELLOW}Warning: Environment '${ENV_NAME}' already exists${NC}"
    read -p "Do you want to remove and recreate it? (y/n) " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        echo "Removing existing environment..."
        conda env remove -n ${ENV_NAME} -y
    else
        echo "Exiting setup. Use 'conda activate ${ENV_NAME}' to use existing environment."
        exit 0
    fi
fi

# Create conda environment
echo ""
echo "Creating conda environment from environment.yml..."

# Try main environment file first
if conda env create -f environment.yml; then
    echo ""
    echo -e "${GREEN}✓ Conda environment created${NC}"
else
    echo ""
    echo -e "${YELLOW}Warning: Failed to create environment with environment.yml${NC}"
    echo "This is often due to dependency conflicts."
    echo ""
    read -p "Try simplified environment (environment_simple.yml)? (y/n) " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        echo "Creating environment with simplified dependencies..."
        if conda env create -f environment_simple.yml; then
            echo ""
            echo -e "${GREEN}✓ Conda environment created with simplified dependencies${NC}"
        else
            echo -e "${RED}Error: Failed to create conda environment${NC}"
            echo ""
            echo "Alternative: Use pip with virtual environment:"
            echo "  python -m venv venv"
            echo "  source venv/bin/activate"
            echo "  pip install -r requirements.txt"
            exit 1
        fi
    else
        echo -e "${RED}Setup cancelled${NC}"
        exit 1
    fi
fi

# Activate environment
echo ""
echo "Activating environment..."
eval "$(conda shell.bash hook)"
conda activate ${ENV_NAME}

# Install package in development mode
echo ""
echo "Installing safety_system package in development mode..."
pip install -e .

echo ""
echo -e "${GREEN}✓ Package installed${NC}"

# Create necessary directories
echo ""
echo "Creating necessary directories..."
mkdir -p models/checkpoints
mkdir -p models/configs
mkdir -p datasets/ppe_attire
mkdir -p datasets/smoke_fire
mkdir -p datasets/annotations
mkdir -p configs/camera_configs
mkdir -p configs/semantic_maps
mkdir -p logs
mkdir -p video_clips

echo -e "${GREEN}✓ Directories created${NC}"

# Check for CUDA
echo ""
echo "Checking CUDA availability..."
python -c "import torch; print('CUDA available:', torch.cuda.is_available()); print('CUDA version:', torch.version.cuda if torch.cuda.is_available() else 'N/A')" || echo -e "${YELLOW}Warning: Could not check CUDA${NC}"

# Check MongoDB
echo ""
echo "Checking MongoDB..."
if command -v mongod &> /dev/null; then
    echo -e "${GREEN}✓ MongoDB found${NC}"
    MONGO_VERSION=$(mongod --version | head -n 1)
    echo "  Version: ${MONGO_VERSION}"
else
    echo -e "${YELLOW}Warning: MongoDB not found${NC}"
    echo "  Install MongoDB for alert storage:"
    echo "  Ubuntu: sudo apt-get install -y mongodb"
    echo "  macOS: brew install mongodb-community"
fi

# Check FFmpeg
echo ""
echo "Checking FFmpeg..."
if command -v ffmpeg &> /dev/null; then
    echo -e "${GREEN}✓ FFmpeg found${NC}"
    FFMPEG_VERSION=$(ffmpeg -version | head -n 1)
    echo "  Version: ${FFMPEG_VERSION}"
else
    echo -e "${YELLOW}Warning: FFmpeg not found${NC}"
    echo "  Install FFmpeg for video processing:"
    echo "  Ubuntu: sudo apt-get install -y ffmpeg"
    echo "  macOS: brew install ffmpeg"
fi

# Run tests
echo ""
read -p "Do you want to run tests? (y/n) " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    echo "Running tests..."
    pytest tests/ -v || echo -e "${YELLOW}Some tests failed (this is normal if models are not downloaded)${NC}"
fi

# Summary
echo ""
echo "=========================================="
echo -e "${GREEN}Setup Complete!${NC}"
echo "=========================================="
echo ""
echo "Next steps:"
echo "1. Activate environment:"
echo "   conda activate ${ENV_NAME}"
echo ""
echo "2. Download model weights (if not already done):"
echo "   python scripts/download_models.py"
echo ""
echo "3. Configure system:"
echo "   Edit configs/system_config.yaml"
echo ""
echo "4. Run system:"
echo "   python -m safety_system.main --config configs/system_config.yaml"
echo ""
echo "For more information, see README.md and CLAUDE.md"
echo ""
