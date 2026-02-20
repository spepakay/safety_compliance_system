# Starting Without MongoDB

For testing and development, you can run the Safety Compliance System without MongoDB.

## Quick Solution

### Option 1: Configure System to Skip Database

Edit `configs/system_config.yaml` and disable the database:

```yaml
# Database Configuration
database:
  enabled: false  # Set to false to skip MongoDB
  host: 'localhost'
  port: 27017
  db_name: 'safety_compliance'
```

With this setting:
- ✓ All detection modules work normally
- ✓ System runs and processes video
- ✓ Detections are logged to console/files
- ✗ Alerts are NOT stored in database
- ✗ Video clips are NOT saved

### Option 2: Use File-Based Storage

The system can log alerts to JSON files instead:

Edit `configs/system_config.yaml`:

```yaml
# Database Configuration
database:
  enabled: false

# Alert Configuration
alerts:
  enabled: true
  storage_type: 'file'  # Use file storage instead of MongoDB
  storage_path: 'alerts/'  # Directory for alert JSON files
  video_clip_duration: 3
```

Alerts will be saved as JSON files in the `alerts/` directory.

### Option 3: Install MongoDB System-Wide

If you need full database functionality:

**Ubuntu/Debian:**
```bash
./scripts/install_mongodb.sh
```

This installs MongoDB as a system service (no Docker).

## Why MongoDB Docker Might Fail

The Docker MongoDB container can fail due to:
1. **Permission issues** - Docker volume permissions
2. **SELinux/AppArmor** - Security policies blocking access
3. **Existing MongoDB** - Port 27017 already in use

## Alternative: Test Without Alerts

For testing the detection pipeline only:

```python
from safety_system import SafetyComplianceSystem

# Initialize with minimal config
config = {
    'device': 'cuda',
    'database': {'enabled': False},
    'alerts': {'enabled': False}
}

system = SafetyComplianceSystem(config)

# Add camera (alerts disabled)
system.add_camera('test_camera', {
    'rtsp_url': 'rtsp://camera:554/stream',
    'location': 'Test Area',
    'ppe_required': ['hardhat'],
    'enable_smoke_fire': False
})

# Process frames without storing alerts
# Detections will be logged to console
await system.start_monitoring()
```

## Running System Check

The system check will warn about MongoDB but won't fail:

```bash
./scripts/check_system.sh
```

Output:
```
✓ Python
✓ Conda
✓ CUDA available
⚠ MongoDB is not running  # Warning, not error
✓ All Python packages
...
```

## When You Need MongoDB

MongoDB is **required** for:
- Storing alerts in database
- Saving video clips with alerts
- Alert dashboard/UI
- Historical alert queries
- False alarm tagging

MongoDB is **NOT required** for:
- Testing detection models
- Processing video streams
- PPE/smoke/fire detection
- Object tracking
- Development and testing

## Summary

**For development/testing:**
```yaml
# configs/system_config.yaml
database:
  enabled: false

alerts:
  enabled: false  # or use file storage
```

**For production:**
```bash
# Install MongoDB system-wide
./scripts/install_mongodb.sh

# Or use MongoDB Atlas (cloud)
# Get connection string and add to config
```

## Next Steps

1. **Test without MongoDB:**
   ```bash
   # Edit config to disable database
   nano configs/system_config.yaml

   # Set database.enabled: false

   # Run system
   ./scripts/start_system.sh
   ```

2. **When ready for full features:**
   ```bash
   # Install MongoDB
   ./scripts/install_mongodb.sh

   # Enable in config
   # database.enabled: true

   # Restart system
   ./scripts/start_system.sh
   ```

The Safety Compliance System is designed to work with or without MongoDB depending on your needs!
