#!/bin/bash
# Start Safety Compliance System

set -e

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

echo -e "${BLUE}=========================================="
echo "Safety Compliance System - Startup"
echo -e "==========================================${NC}"
echo ""

# Default values
CONFIG="configs/system_config.yaml"
MODE="edge"
CAMERAS=4

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --config)
            CONFIG="$2"
            shift 2
            ;;
        --mode)
            MODE="$2"
            shift 2
            ;;
        --cameras)
            CAMERAS="$2"
            shift 2
            ;;
        --help)
            echo "Usage: ./scripts/start_system.sh [OPTIONS]"
            echo ""
            echo "Options:"
            echo "  --config PATH     Configuration file (default: configs/system_config.yaml)"
            echo "  --mode MODE       Deployment mode: edge|cloud|hybrid (default: edge)"
            echo "  --cameras NUM     Number of cameras (default: 4)"
            echo "  --help            Show this help message"
            echo ""
            exit 0
            ;;
        *)
            echo -e "${RED}Unknown option: $1${NC}"
            echo "Use --help for usage information"
            exit 1
            ;;
    esac
done

# Check if conda environment is activated
if [[ "$CONDA_DEFAULT_ENV" != "safety_system" ]]; then
    echo -e "${YELLOW}Warning: safety_system environment not activated${NC}"
    echo "Activating environment..."
    eval "$(conda shell.bash hook)"
    conda activate safety_system
fi

# Check MongoDB
echo "Checking MongoDB..."
if ! pgrep -x "mongod" > /dev/null; then
    echo -e "${YELLOW}Warning: MongoDB is not running${NC}"
    echo "Starting MongoDB..."

    # Try to start MongoDB
    if command -v systemctl &> /dev/null; then
        sudo systemctl start mongod || echo -e "${RED}Could not start MongoDB${NC}"
    elif command -v service &> /dev/null; then
        sudo service mongod start || echo -e "${RED}Could not start MongoDB${NC}"
    else
        echo -e "${RED}Please start MongoDB manually${NC}"
    fi
else
    echo -e "${GREEN}✓ MongoDB is running${NC}"
fi

# Check config file
if [ ! -f "$CONFIG" ]; then
    echo -e "${RED}Error: Config file not found: $CONFIG${NC}"
    exit 1
fi

echo -e "${GREEN}✓ Config file found${NC}"

# Display configuration
echo ""
echo "Configuration:"
echo "  Config file: $CONFIG"
echo "  Mode: $MODE"
echo "  Cameras: $CAMERAS"
echo ""

# Check for model files
echo "Checking model files..."
MODELS_DIR="models/checkpoints"
REQUIRED_MODELS=("yolov8n.pt" "ppe_detector.pt" "smoke_fire_detector.pt")
MISSING_MODELS=()

for model in "${REQUIRED_MODELS[@]}"; do
    if [ ! -f "$MODELS_DIR/$model" ]; then
        MISSING_MODELS+=("$model")
    fi
done

if [ ${#MISSING_MODELS[@]} -ne 0 ]; then
    echo -e "${YELLOW}Warning: Missing model files:${NC}"
    for model in "${MISSING_MODELS[@]}"; do
        echo "  - $model"
    done
    echo ""
    echo "Download models with: python scripts/download_models.py"
    echo ""
    read -p "Continue anyway? (y/n) " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        exit 1
    fi
else
    echo -e "${GREEN}✓ All model files found${NC}"
fi

# Create logs directory
mkdir -p logs

# Start system
echo ""
echo -e "${BLUE}=========================================="
echo "Starting Safety Compliance System..."
echo -e "==========================================${NC}"
echo ""

# Run with logging
LOG_FILE="logs/system_$(date +%Y%m%d_%H%M%S).log"

python -m safety_system.main \
    --config "$CONFIG" \
    --cameras "$CAMERAS" \
    2>&1 | tee "$LOG_FILE"

# Note: This is a placeholder. Actual main.py needs to be implemented
# with proper argument parsing
