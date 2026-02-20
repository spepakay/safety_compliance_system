# Running Without Kafka

## Overview

The Safety Compliance System can run completely without Kafka, using HTTP-only mode for event uploads. This eliminates all Kafka connection errors.

## Configuration

### 1. Disable Kafka in Gradio App Config

Edit `gradio_app/config/app_config.yaml`:

```yaml
kafka:
  bootstrap_servers: localhost:9092
  topic: safety-events
  enabled: false  # Disabled - using HTTP fallback only
```

### 2. How It Works

When Kafka is disabled:

1. **Gradio App**: 
   - Kafka monitor is disabled
   - No connection attempts to Kafka
   - No connection errors in logs

2. **Edge Pipeline**:
   - Kafka producer is not initialized
   - Events are uploaded directly via HTTP POST to backend
   - Config: `kafka.enabled: false` in pipeline config

3. **Event Flow**:
   ```
   Edge Pipeline → HTTP POST → Backend Service → MongoDB
   ```

### 3. Benefits

- ✅ No Kafka setup required
- ✅ No connection errors
- ✅ Simpler architecture
- ✅ Works out of the box
- ✅ Events still stored in MongoDB (if backend service running)

### 4. Limitations

- ⚠️ No Kafka event monitoring in Gradio UI
- ⚠️ No high-throughput event streaming
- ⚠️ Events require backend service to be running

## Testing

After disabling Kafka:

1. Restart the Gradio app:
   ```bash
   python -m gradio_app.run_app
   ```

2. Check logs - you should see:
   ```
   Kafka monitoring disabled - using HTTP fallback only
   ```

3. No Kafka connection errors should appear

4. Start pipeline - events will upload via HTTP

## Backend Service

The backend service can also run without Kafka:

```bash
cd backend/services/event_service

# Don't set KAFKA_ENABLED (defaults to false)
export MONGODB_URI=mongodb://localhost:27017/
export MONGODB_DB_NAME=safety_compliance

python main.py
```

Events will be received via HTTP POST at `/api/events` endpoint.

## Re-enabling Kafka

If you want to use Kafka later:

1. Set `kafka.enabled: true` in `gradio_app/config/app_config.yaml`
2. Start Kafka broker (see `KAFKA_SETUP.md`)
3. Restart the app

