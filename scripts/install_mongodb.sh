#!/bin/bash
# Install MongoDB on Ubuntu/Debian

set -e

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

echo -e "${BLUE}=========================================="
echo "MongoDB Installation Script"
echo -e "==========================================${NC}"
echo ""

# Check if running on Ubuntu/Debian
if ! command -v apt-get &> /dev/null; then
    echo -e "${RED}Error: This script is for Ubuntu/Debian systems${NC}"
    echo "For other systems:"
    echo "  macOS: brew install mongodb-community"
    echo "  See: https://docs.mongodb.com/manual/installation/"
    exit 1
fi

# Check if MongoDB already installed
if command -v mongod &> /dev/null; then
    echo -e "${GREEN}MongoDB is already installed${NC}"
    MONGO_VERSION=$(mongod --version | head -n 1)
    echo "Version: $MONGO_VERSION"
    echo ""
    read -p "Reinstall anyway? (y/n) " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        exit 0
    fi
fi

# Detect Ubuntu version
if [ -f /etc/os-release ]; then
    . /etc/os-release
    UBUNTU_CODENAME=$UBUNTU_CODENAME
else
    echo -e "${RED}Could not detect Ubuntu version${NC}"
    exit 1
fi

echo "Detected Ubuntu: $UBUNTU_CODENAME"
echo ""

# Import MongoDB public GPG key
echo "1. Importing MongoDB GPG key..."
curl -fsSL https://www.mongodb.org/static/pgp/server-7.0.asc | \
    sudo gpg --dearmor -o /usr/share/keyrings/mongodb-server-7.0.gpg

if [ $? -eq 0 ]; then
    echo -e "${GREEN}✓ GPG key imported${NC}"
else
    echo -e "${RED}✗ Failed to import GPG key${NC}"
    exit 1
fi

# Create list file
echo ""
echo "2. Adding MongoDB repository..."
echo "deb [ arch=amd64,arm64 signed-by=/usr/share/keyrings/mongodb-server-7.0.gpg ] https://repo.mongodb.org/apt/ubuntu $UBUNTU_CODENAME/mongodb-org/7.0 multiverse" | \
    sudo tee /etc/apt/sources.list.d/mongodb-org-7.0.list

if [ $? -eq 0 ]; then
    echo -e "${GREEN}✓ Repository added${NC}"
else
    echo -e "${RED}✗ Failed to add repository${NC}"
    exit 1
fi

# Update package database
echo ""
echo "3. Updating package database..."
sudo apt-get update

# Install MongoDB
echo ""
echo "4. Installing MongoDB..."
sudo apt-get install -y mongodb-org

if [ $? -eq 0 ]; then
    echo -e "${GREEN}✓ MongoDB installed${NC}"
else
    echo -e "${RED}✗ Failed to install MongoDB${NC}"
    exit 1
fi

# Start MongoDB
echo ""
echo "5. Starting MongoDB service..."
sudo systemctl start mongod

if [ $? -eq 0 ]; then
    echo -e "${GREEN}✓ MongoDB started${NC}"
else
    echo -e "${YELLOW}⚠ Could not start MongoDB${NC}"
    echo "Try: sudo systemctl start mongod"
fi

# Enable MongoDB to start on boot
echo ""
echo "6. Enabling MongoDB to start on boot..."
sudo systemctl enable mongod

if [ $? -eq 0 ]; then
    echo -e "${GREEN}✓ MongoDB enabled${NC}"
else
    echo -e "${YELLOW}⚠ Could not enable MongoDB${NC}"
fi

# Check status
echo ""
echo "7. Checking MongoDB status..."
sudo systemctl status mongod --no-pager | head -10

# Verify installation
echo ""
echo "8. Verifying installation..."
sleep 2
if pgrep -x "mongod" > /dev/null; then
    echo -e "${GREEN}✓ MongoDB is running${NC}"
    MONGO_VERSION=$(mongod --version | head -n 1)
    echo "Version: $MONGO_VERSION"
else
    echo -e "${YELLOW}⚠ MongoDB is not running${NC}"
    echo "Start with: sudo systemctl start mongod"
fi

# Create database and user (optional)
echo ""
read -p "Do you want to create a database for safety_compliance? (y/n) " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    echo "Creating database..."

    # Wait for MongoDB to be ready
    sleep 3

    # Create database using mongosh (MongoDB Shell)
    mongosh --eval "
        use safety_compliance;
        db.createCollection('alerts');
        db.createCollection('cameras');
        print('Database created successfully');
    " 2>/dev/null || mongosh --eval "
        use safety_compliance;
        db.createCollection('alerts');
        db.createCollection('cameras');
        print('Database created successfully');
    "

    if [ $? -eq 0 ]; then
        echo -e "${GREEN}✓ Database created${NC}"
    else
        echo -e "${YELLOW}⚠ Could not create database (will be created automatically on first use)${NC}"
    fi
fi

echo ""
echo -e "${BLUE}=========================================="
echo "Installation Complete!"
echo -e "==========================================${NC}"
echo ""
echo "MongoDB is installed and running"
echo ""
echo "Useful commands:"
echo "  Start:   sudo systemctl start mongod"
echo "  Stop:    sudo systemctl stop mongod"
echo "  Status:  sudo systemctl status mongod"
echo "  Connect: mongosh"
echo ""
echo "Connection string for apps:"
echo "  mongodb://localhost:27017/safety_compliance"
echo ""
