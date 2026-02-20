# Gradio Safety Compliance Analysis Application

A standalone Gradio web application for comprehensive alarm analysis, real-time monitoring, and camera management for the Safety Compliance System.

## Features

### Dashboard
- Alarm statistics (total, by severity, by status)
- Interactive charts:
  - Severity distribution (pie chart)
  - Alarm types (bar chart)
  - Alarms by camera (bar chart)
  - Time series trends (line chart)
- Date range filtering
- Export to CSV/JSON

### Real-time Monitor
- Live alarm feed with auto-refresh
- Filtering by camera, severity, and type
- Alarm details view
- Status updates

### Admin Interface
- Add cameras with:
  - Site name and camera name
  - Stream types: local file, directory, RTSP, HTTP
  - File upload support for local videos
- Camera list management
- Enable/disable cameras
- Delete cameras

### Pipeline Control
- Start/stop CPU-based realtime pipeline
- Monitor pipeline status and logs
- View active cameras
- Kafka event statistics
- Real-time event monitoring

## Installation

1. Install additional dependencies:
```bash
pip install -r requirements_gradio.txt
```

2. Ensure MongoDB is running and accessible

3. (Optional) Ensure Kafka is running if you want to use event monitoring

## Configuration

Edit `gradio_app/config/app_config.yaml`:

```yaml
mongodb:
  host: localhost
  port: 27017
  db_name: safety_compliance
  collection: alerts

kafka:
  bootstrap_servers: localhost:9092
  topic: safety-events
  enabled: true

pipeline:
  cpu_mode: true
  config_path: configs/edge/example_edge_config.yaml
  working_dir: .
```

## Usage

### Run the application:

```bash
# Using the launcher script
python -m gradio_app.run_app

# Or directly
python -m gradio_app.app

# With custom config
python -m gradio_app.app --config /path/to/config.yaml
```

The application will be available at `http://localhost:7860` (or the port specified in config).

## Architecture

- **Database Module**: MongoDB integration for alarm queries
- **Config Module**: Camera configuration management
- **Pipeline Module**: CPU pipeline control and Kafka monitoring
- **Analysis Module**: Dashboard statistics and charts
- **Monitoring Module**: Real-time alarm monitoring
- **Admin Module**: Camera management interface

## Integration

The application integrates with:
- MongoDB: Reads alarms from the `alerts` collection
- Existing pipeline: Controls the CPU-based `SafetyComplianceEdge` process
- Kafka: Monitors event stream for real-time updates

## Notes

- Admin interface has no authentication (as per requirements)
- Camera configurations are stored locally by default (can use MongoDB)
- Pipeline generates events to Kafka when running
- All events are published to Kafka (configurable)

