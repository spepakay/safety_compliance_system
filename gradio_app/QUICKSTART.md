# Quick Start Guide

## Installation

1. **Run the setup script:**
```bash
python gradio_app/setup.py
```

This will:
- Install all required dependencies (gradio, plotly, pandas, psutil, pymongo)
- Verify module imports
- Create necessary directories
- Verify configuration

2. **Verify setup:**
```bash
python gradio_app/test_setup.py
```

## Configuration

Edit `gradio_app/config/app_config.yaml` to configure:

- **MongoDB**: Set host, port, database name
- **Kafka**: Set bootstrap servers and topic (if using Kafka)
- **Pipeline**: Set paths and working directory
- **App**: Set port and other settings

## Running the Application

### Basic Usage

```bash
python -m gradio_app.run_app
```

Or with custom config:

```bash
python -m gradio_app.run_app --config /path/to/config.yaml
```

### Access the Application

Once started, open your browser to:
```
http://localhost:7860
```

(Or the port specified in your config)

## Features

### Dashboard Tab
- View alarm statistics
- Interactive charts (severity, type, camera, time series)
- Filter by date range and camera
- Export to CSV/JSON

### Real-time Monitor Tab
- Live alarm feed
- Filter by camera, severity, type
- Auto-refresh capability
- Alarm details view

### Admin Tab
- Add cameras:
  - Site name and camera name
  - Stream types: local file, directory, RTSP, HTTP
  - File upload for local videos
- Manage cameras (enable/disable, delete)

### Pipeline Control Tab
- Start/stop CPU-based realtime pipeline
- Monitor pipeline status and logs
- View active cameras
- Kafka event statistics

## Troubleshooting

### MongoDB Connection Issues

If MongoDB is not running, the app will still start but with limited functionality:
- Dashboard will show empty data
- Real-time monitor will be empty
- Admin and Pipeline Control will work normally

To fix:
1. Start MongoDB: `sudo systemctl start mongod` (or use Docker)
2. Verify connection in the app logs

### Kafka Connection Issues

If Kafka is not running:
- Pipeline will still work
- Kafka event monitoring will be disabled
- Events will be stored in MongoDB only (if configured)

### Module Import Errors

If you see import errors:
```bash
pip install -r requirements_gradio.txt
pip install pymongo
```

### Configuration Errors

Check that `gradio_app/config/app_config.yaml` exists and is valid YAML.

## Next Steps

1. **Start MongoDB** (if not already running):
   ```bash
   # Using systemd
   sudo systemctl start mongod
   
   # Or using Docker
   docker run -d -p 27017:27017 --name safety_mongodb mongo:5.0
   ```

2. **Start Kafka** (optional, for event monitoring):
   ```bash
   # Follow Kafka setup instructions
   ```

3. **Add cameras** via the Admin tab

4. **Start the pipeline** via the Pipeline Control tab

5. **View alarms** in the Dashboard and Real-time Monitor tabs

