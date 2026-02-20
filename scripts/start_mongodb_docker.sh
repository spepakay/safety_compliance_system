#!/bin/bash
# Start MongoDB using Docker (alternative to system installation)

set -e

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

echo -e "${BLUE}=========================================="
echo "MongoDB Docker Setup"
echo -e "==========================================${NC}"
echo ""

# Check if Docker is installed
if ! command -v docker &> /dev/null; then
    echo -e "${RED}Error: Docker is not installed${NC}"
    echo ""
    echo "Install Docker:"
    echo "  Ubuntu: curl -fsSL https://get.docker.com | sh"
    echo "  macOS: brew install --cask docker"
    echo "  Or visit: https://docs.docker.com/get-docker/"
    exit 1
fi

echo -e "${GREEN}✓ Docker found${NC}"

# Check if MongoDB container already exists
if docker ps -a --format '{{.Names}}' | grep -q "^safety_mongodb$"; then
    echo ""
    echo "MongoDB container 'safety_mongodb' already exists"

    # Check if it's running
    if docker ps --format '{{.Names}}' | grep -q "^safety_mongodb$"; then
        echo -e "${GREEN}✓ MongoDB is already running${NC}"
        echo ""
        echo "Connection string: mongodb://localhost:27017/safety_compliance"
        echo ""
        echo "To stop: docker stop safety_mongodb"
        echo "To restart: docker restart safety_mongodb"
        exit 0
    else
        echo "Starting existing container..."
        docker start safety_mongodb
        echo -e "${GREEN}✓ MongoDB started${NC}"
        echo ""
        echo "Connection string: mongodb://localhost:27017/safety_compliance"
        exit 0
    fi
fi

# Pull MongoDB image
echo ""
echo "Pulling MongoDB Docker image..."
docker pull mongodb/mongodb-community-server:7.0-ubuntu2204

if [ $? -ne 0 ]; then
    echo -e "${RED}Failed to pull MongoDB image${NC}"
    exit 1
fi

echo -e "${GREEN}✓ Image downloaded${NC}"

# Create data directory
MONGO_DATA_DIR="$HOME/.mongodb_data"
mkdir -p "$MONGO_DATA_DIR"
echo ""
echo "MongoDB data will be stored in: $MONGO_DATA_DIR"

# Run MongoDB container
echo ""
echo "Starting MongoDB container..."
docker run -d \
    --name safety_mongodb \
    -p 27017:27017 \
    -v "$MONGO_DATA_DIR:/data/db" \
    --restart unless-stopped \
    mongodb/mongodb-community-server:7.0-ubuntu2204

if [ $? -eq 0 ]; then
    echo -e "${GREEN}✓ MongoDB container started${NC}"
else
    echo -e "${RED}✗ Failed to start MongoDB container${NC}"
    exit 1
fi

# Wait for MongoDB to be ready
echo ""
echo "Waiting for MongoDB to be ready..."
sleep 5

# Check if MongoDB is accessible
if docker exec safety_mongodb mongosh --eval "db.version()" > /dev/null 2>&1; then
    echo -e "${GREEN}✓ MongoDB is ready${NC}"
    MONGO_VERSION=$(docker exec safety_mongodb mongosh --quiet --eval "db.version()")
    echo "Version: $MONGO_VERSION"
else
    echo -e "${YELLOW}⚠ MongoDB may still be starting up${NC}"
fi

echo ""
echo -e "${BLUE}=========================================="
echo "MongoDB Docker Setup Complete!"
echo -e "==========================================${NC}"
echo ""
echo "Connection Details:"
echo "  Host: localhost"
echo "  Port: 27017"
echo "  Database: safety_compliance"
echo "  Connection String: mongodb://localhost:27017/safety_compliance"
echo ""
echo "Useful Docker Commands:"
echo "  Stop:     docker stop safety_mongodb"
echo "  Start:    docker start safety_mongodb"
echo "  Restart:  docker restart safety_mongodb"
echo "  Status:   docker ps | grep safety_mongodb"
echo "  Logs:     docker logs safety_mongodb"
echo "  Shell:    docker exec -it safety_mongodb mongosh"
echo "  Remove:   docker rm -f safety_mongodb"
echo ""
echo "Data Location: $MONGO_DATA_DIR"
echo ""
echo "The container will automatically restart unless stopped."
echo ""
