# Installation Guide

This guide provides multiple installation methods for the Safety Compliance System.

## Prerequisites

### Required
- **Python 3.10** (Python 3.8-3.11 supported)
- **CUDA 11.8+** (for GPU acceleration)
- **MongoDB 5.0+** (for alert storage)
- **FFmpeg** (for video processing)

### Hardware Requirements
- **Minimum**: 16GB RAM, 500GB storage
- **GPU**: NVIDIA GPU with CUDA support (recommended)
  - Jetson Xavier/Orin for edge deployment
  - RTX 4080/4090 for high-performance edge
  - Cloud: AWS g4dn instances or equivalent

## Quick Install (Recommended)

### Method 1: Automated Setup Script

```bash
# Run the setup script
./setup.sh
```

This script will:
1. Check for conda installation
2. Create conda environment (tries `environment.yml`, falls back to `environment_simple.yml`)
3. Install the package in development mode
4. Create necessary directories
5. Check system dependencies (CUDA, MongoDB, FFmpeg)
6. Optionally run tests

**If the script encounters dependency conflicts**, it will automatically try the simplified environment.

## Manual Installation Methods

### Method 2: Conda with Specific Environment File

#### Option A: Full Environment (Pinned Versions)
```bash
# Create environment with pinned versions
conda env create -f environment.yml
conda activate safety_system
pip install -e .
```

#### Option B: Simplified Environment (Flexible Versions)
```bash
# Create environment with flexible versions (recommended if Option A fails)
conda env create -f environment_simple.yml
conda activate safety_system
pip install -e .
```

### Method 3: Pip with Virtual Environment

#### For GPU Systems
```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Install package
pip install -e .
```

#### For CPU-Only Systems
```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate

# Install CPU-only dependencies
pip install -r requirements_cpu.txt

# Install package
pip install -e .
```

### Method 4: Conda + Pip Hybrid (Most Reliable)

This method uses conda for system packages and pip for Python packages:

```bash
# Create minimal conda environment
conda create -n safety_system python=3.10
conda activate safety_system

# Install PyTorch with CUDA (adjust cuda version as needed)
conda install pytorch torchvision pytorch-cuda=11.8 -c pytorch -c nvidia

# Install remaining packages with pip
pip install -r requirements.txt

# Install package
pip install -e .
```

## Troubleshooting Common Issues

### Issue 1: Conda Dependency Conflicts

**Error**: `LibMambaUnsatisfiableError` or package conflicts

**Solutions**:
1. Try the simplified environment:
   ```bash
   conda env create -f environment_simple.yml
   ```

2. Use the hybrid approach (Method 4 above)

3. Clear conda cache and retry:
   ```bash
   conda clean --all
   conda env create -f environment.yml
   ```

### Issue 2: CUDA Version Mismatch

**Error**: `RuntimeError: CUDA error` or `torch.cuda.is_available() returns False`

**Solutions**:
1. Check your CUDA version:
   ```bash
   nvidia-smi  # Look at CUDA Version
   ```

2. Install matching PyTorch version:
   ```bash
   # For CUDA 11.8
   conda install pytorch torchvision pytorch-cuda=11.8 -c pytorch -c nvidia

   # For CUDA 12.1
   conda install pytorch torchvision pytorch-cuda=12.1 -c pytorch -c nvidia

   # For CPU only
   conda install pytorch torchvision cpuonly -c pytorch
   ```

### Issue 3: OpenCV Conflicts

**Error**: OpenCV import errors or conflicts with opencv-python

**Solution**: Use opencv-python from pip instead of conda opencv:
```bash
# Remove conda opencv
conda remove opencv

# Install opencv-python via pip
pip install opencv-python==4.8.0.74
```

### Issue 4: ByteTrack Dependencies (lap, filterpy)

**Error**: `lap` or `filterpy` installation fails

**Solution**:
```bash
# Install build tools first
conda install -c conda-forge gcc_linux-64 gxx_linux-64  # Linux
# or
brew install gcc  # macOS

# Then install lap
pip install lap==0.4.0
pip install filterpy==1.4.5
```

### Issue 5: MongoDB Not Installed

**Error**: `mongod: command not found`

**Solutions**:

**Ubuntu/Debian**:
```bash
# Import MongoDB public GPG key
wget -qO - https://www.mongodb.org/static/pgp/server-6.0.asc | sudo apt-key add -

# Add MongoDB repository
echo "deb [ arch=amd64,arm64 ] https://repo.mongodb.org/apt/ubuntu focal/mongodb-org/6.0 multiverse" | sudo tee /etc/apt/sources.list.d/mongodb-org-6.0.list

# Update and install
sudo apt-get update
sudo apt-get install -y mongodb-org

# Start MongoDB
sudo systemctl start mongod
sudo systemctl enable mongod
```

**macOS**:
```bash
brew tap mongodb/brew
brew install mongodb-community
brew services start mongodb-community
```

### Issue 6: FFmpeg Not Installed

**Ubuntu/Debian**:
```bash
sudo apt-get update
sudo apt-get install -y ffmpeg
```

**macOS**:
```bash
brew install ffmpeg
```

## Verification

After installation, verify your setup:

```bash
# Check system status
./scripts/check_system.sh
```

This will verify:
- Python and conda installation
- All Python packages
- CUDA availability
- MongoDB status
- FFmpeg installation
- Directory structure
- Configuration files

### Manual Verification Commands

```bash
# Check Python version
python --version  # Should be 3.10.x

# Check PyTorch and CUDA
python -c "import torch; print(f'PyTorch: {torch.__version__}'); print(f'CUDA available: {torch.cuda.is_available()}')"

# Check OpenCV
python -c "import cv2; print(f'OpenCV: {cv2.__version__}')"

# Check other packages
python -c "import ultralytics, pymongo, aiohttp; print('All packages imported successfully')"

# Check MongoDB
mongod --version
pgrep -x mongod  # Should return a process ID if running

# Check FFmpeg
ffmpeg -version
```

## Post-Installation Steps

1. **Download Models**:
   ```bash
   python scripts/download_models.py
   ```

2. **Configure System**:
   ```bash
   # Edit configuration file
   nano configs/system_config.yaml
   ```

3. **Run Tests**:
   ```bash
   pytest tests/ -v
   ```

4. **Start System**:
   ```bash
   ./scripts/start_system.sh
   ```

## Environment Variables (Optional)

Create a `.env` file for sensitive configuration:

```bash
# MongoDB
MONGODB_HOST=localhost
MONGODB_PORT=27017
MONGODB_DB=safety_compliance

# AWS (optional)
AWS_ACCESS_KEY_ID=your_key
AWS_SECRET_ACCESS_KEY=your_secret
AWS_REGION=us-east-1

# RTSP Credentials (if needed)
RTSP_USERNAME=admin
RTSP_PASSWORD=password
```

## Docker Installation (Alternative)

If you prefer containerized deployment:

```bash
# Build Docker image
cd deployment/docker
docker build -t safety-system:latest -f Dockerfile.edge .

# Run container
docker run -d \
  --name safety-system \
  --gpus all \
  -v $(pwd)/configs:/app/configs \
  -v $(pwd)/models:/app/models \
  -v $(pwd)/logs:/app/logs \
  safety-system:latest
```

## Uninstallation

### Remove Conda Environment
```bash
conda deactivate
conda env remove -n safety_system
```

### Remove Virtual Environment
```bash
deactivate
rm -rf venv/
```

### Remove Package
```bash
pip uninstall safety_system
```

## Getting Help

If you encounter issues not covered here:

1. Check the main [README.md](README.md)
2. Review [CLAUDE.md](CLAUDE.md) for development details
3. Run system check: `./scripts/check_system.sh`
4. Check logs: `tail -f logs/system_*.log`
5. Open an issue on GitHub with:
   - Error message
   - Output of `./scripts/check_system.sh`
   - Python version
   - CUDA version (from `nvidia-smi`)

## Platform-Specific Notes

### Jetson Devices
- Use JetPack SDK for CUDA/cuDNN
- May need to build some packages from source
- TensorRT optimization recommended for 8+ cameras

### Windows
- Install Visual Studio Build Tools for C++ compilation
- Use Windows Subsystem for Linux (WSL2) for best compatibility
- FFmpeg available via Chocolatey: `choco install ffmpeg`

### macOS
- Limited to CPU mode (no CUDA support)
- Use Homebrew for system dependencies
- M1/M2 Macs: PyTorch has native Apple Silicon support

## Recommended Installation Path

For most users, follow this path:

1. **Start**: Run `./setup.sh`
2. **If it fails**: Try `conda env create -f environment_simple.yml`
3. **Still failing**: Use Method 4 (Conda + Pip Hybrid)
4. **Last resort**: Use pure pip with virtual environment

The automated setup script (Method 1) handles most of these fallbacks automatically.
