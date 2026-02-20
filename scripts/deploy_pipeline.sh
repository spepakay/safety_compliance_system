#!/bin/bash
# Deploy Pipeline

DEVICE=${1:-edge}
NUM_CAMERAS=${2:-4}

echo "=== Deploying Safety Compliance Pipeline ==="
echo "Device: $DEVICE"
echo "Cameras: $NUM_CAMERAS"

if [ "$DEVICE" == "edge" ]; then
    python -m safety_system.main \
        --config ../configs/edge_config.yaml \
        --cameras $NUM_CAMERAS
elif [ "$DEVICE" == "cloud" ]; then
    python -m safety_system.main \
        --config ../configs/cloud_config.yaml \
        --cameras $NUM_CAMERAS
else
    echo "Unknown device type: $DEVICE"
    exit 1
fi
