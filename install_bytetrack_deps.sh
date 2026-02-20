#!/bin/bash
# Install ByteTrack dependencies separately
# These packages require compilation and may fail on some systems

set -e

echo "Installing ByteTrack dependencies..."
echo "This may take a few minutes..."
echo ""

# Activate environment
if [[ "$CONDA_DEFAULT_ENV" != "safety_system" ]]; then
    echo "Activating safety_system environment..."
    eval "$(conda shell.bash hook)"
    conda activate safety_system
fi

# Install in order
echo "1. Installing filterpy..."
pip install filterpy==1.4.5

echo "2. Installing motmetrics..."
pip install motmetrics==1.4.0

echo "3. Installing lap (may take a while to compile)..."
pip install lap==0.4.0 || echo "Warning: lap installation failed"

echo "4. Installing cython-bbox..."
pip install cython-bbox==0.1.3 || echo "Warning: cython-bbox installation failed"

echo ""
echo "Done! If any packages failed, ByteTrack tracking may not work."
echo "You can still use SORT tracker as fallback."
