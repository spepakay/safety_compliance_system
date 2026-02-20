# Quick Start Guide

Get the Safety Compliance System running in 5 minutes!

## 1. Install (Choose One Method)

### Method A: Automated (Recommended)
```bash
./setup.sh
```

### Method B: Manual with Conda
```bash
conda env create -f environment_simple.yml
conda activate safety_system
pip install -e .
```

### Method C: Pip Only
```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
pip install -e .
```

**Having issues?** See [INSTALL.md](INSTALL.md) for detailed troubleshooting.

## 2. Download Models

```bash
python scripts/download_models.py
```

This downloads YOLOv8 for object detection. Custom models (PPE, smoke/fire) need separate training.

## 3. Install and Start MongoDB

MongoDB is required for storing alerts and video clips.

### Option A: Install MongoDB System-Wide (Recommended for Production)

**Ubuntu/Debian:**
```bash
./scripts/install_mongodb.sh
```

**macOS:**
```bash
brew tap mongodb/brew
brew install mongodb-community
brew services start mongodb-community
```

### Option B: Use Docker (Easy, No System Installation)

```bash
./scripts/start_mongodb_docker.sh
```

This runs MongoDB in a Docker container. Great for development!

### Option C: Skip MongoDB (Testing Only)

For testing without alerts/storage, you can configure the system to skip MongoDB:

Edit `configs/system_config.yaml`:
```yaml
database:
  enabled: false  # Disable database
```

### Verify MongoDB is Running

```bash
# Check if MongoDB is running
pgrep -x mongod  # System installation
# or
docker ps | grep safety_mongodb  # Docker installation

# Test connection
python -c "from pymongo import MongoClient; client = MongoClient('mongodb://localhost:27017/'); print('MongoDB connected!')"
```

## 4. Configure (Optional)

Edit `configs/edge/example_edge_config.yaml` to customize:
- Device (cuda/cpu)
- Camera settings
- Detection thresholds
- Alert configuration
- Alarm scheduling (periodic, pre-event, post-event intervals)

## 5. Verify Setup

```bash
./scripts/check_system.sh
```

This checks:
- ✓ All dependencies installed
- ✓ CUDA available (if GPU present)
- ✓ MongoDB running
- ✓ Models downloaded

## 6. Run Tests (Optional)

```bash
pytest tests/ -v
```

## 7. Start the System

### Option A: Using Start Script (Recommended)
```bash
./scripts/start_system.sh
```

### Option B: With Custom Config
```bash
./scripts/start_system.sh --config configs/edge_config.yaml --cameras 4
```

### Option C: Manual Start
```bash
python -m safety_system.main --config configs/system_config.yaml
```

## Common Commands

### Check System Status
```bash
./scripts/check_system.sh
```

### View Logs
```bash
# Latest log
tail -f logs/system_*.log

# Or find specific log
ls -lt logs/
tail -f logs/system_20241028_143000.log
```

### Activate Environment
```bash
# Conda
conda activate safety_system

# Virtual environment
source venv/bin/activate  # Linux/macOS
venv\Scripts\activate     # Windows
```

### Run Tests
```bash
# All tests
pytest tests/ -v

# Specific test
pytest tests/test_system.py::TestPPEDetector -v

# With coverage
pytest tests/ --cov=safety_system --cov-report=html
```

### Check CUDA
```bash
python -c "import torch; print(f'CUDA available: {torch.cuda.is_available()}')"
```

### MongoDB Commands
```bash
# Start
sudo systemctl start mongod

# Stop
sudo systemctl stop mongod

# Status
sudo systemctl status mongod

# Connect to database
mongo safety_compliance

# In mongo shell, check alerts
db.alerts.find().limit(5)
```

## Adding Your First Camera

```python
from safety_system import SafetyComplianceSystem

# Initialize
system = SafetyComplianceSystem('configs/system_config.yaml')

# Add camera
system.add_camera('camera_1', {
    'rtsp_url': 'rtsp://192.168.1.100:554/stream1',
    'location': 'Assembly Line A',
    'ppe_required': ['hardhat', 'vest', 'gloves'],
    'enable_smoke_fire': True
})

# Start monitoring
await system.start_monitoring()
```

## Troubleshooting Quick Fixes

### Conda conflicts?
```bash
conda env create -f environment_simple.yml
```

### CUDA not found?
```bash
# Check CUDA version
nvidia-smi

# Install matching PyTorch
conda install pytorch torchvision pytorch-cuda=11.8 -c pytorch -c nvidia
```

### MongoDB not running?
```bash
sudo systemctl start mongod
sudo systemctl enable mongod  # Auto-start on boot
```

### Import errors?
```bash
# Reinstall package
pip install -e .
```

### Missing models?
```bash
python scripts/download_models.py
```

## Project Structure Quick Reference

```
safety_compliance_system/
├── setup.sh                      # Automated setup
├── configs/                      # Configuration files
│   ├── system_config.yaml        # Main config
│   └── edge_config.yaml          # Edge deployment
├── scripts/
│   ├── check_system.sh           # System health check
│   ├── start_system.sh           # Start with checks
│   └── download_models.py        # Download models
├── src/safety_system/            # Source code
│   ├── core/system.py            # Main orchestrator
│   ├── modules/                  # Detection modules
│   ├── streaming/                # RTSP handling
│   └── database/                 # MongoDB client
├── models/checkpoints/           # Model weights (.pt files)
├── tests/                        # Test suite
└── logs/                         # System logs
```

## Performance Targets

| Hardware | Cameras | FPS/Cam | Latency |
|----------|---------|---------|---------|
| Jetson Xavier | 4 | 15-20 | <200ms |
| RTX 4080 | 8-12 | 25-30 | <100ms |
| Cloud VM | 16+ | 10-15 | <500ms |

## Next Steps

1. **Read Full Docs**: See [README.md](README.md) for complete documentation
2. **Development Guide**: See [CLAUDE.md](CLAUDE.md) for architecture details
3. **Installation Issues**: See [INSTALL.md](INSTALL.md) for troubleshooting
4. **Configure Cameras**: Edit camera configs in `configs/camera_configs/`
5. **Train Custom Models**: Use `scripts/train_models.py` (when available)
6. **Deploy to Production**: See deployment scripts in `scripts/`

## Getting Help

1. Check system: `./scripts/check_system.sh`
2. View logs: `tail -f logs/system_*.log`
3. Test components: `pytest tests/test_system.py -v`
4. Read docs: `README.md`, `CLAUDE.md`, `INSTALL.md`
5. Open an issue on GitHub

---

**Ready to go!** Run `./scripts/start_system.sh` to start monitoring.
