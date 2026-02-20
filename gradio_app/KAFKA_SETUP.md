# Kafka Setup and Configuration Guide

## Overview

The Safety Compliance System uses Kafka for event streaming between components:
- **Edge Pipeline** → Publishes events to Kafka
- **Backend Service** → Consumes events from Kafka and stores in MongoDB
- **Gradio App** → Monitors Kafka events for real-time UI updates

## Current Status

**Kafka Broker**: Not running (port 9092 not listening)

## Starting Kafka

### Option 1: Docker (Recommended)

Kafka requires Zookeeper to run. Start both services:

```bash
# Start Zookeeper
docker run -d \
  --name zookeeper \
  -p 2181:2181 \
  -e ZOOKEEPER_CLIENT_PORT=2181 \
  zookeeper:3.7

# Start Kafka
docker run -d \
  --name kafka \
  -p 9092:9092 \
  -e KAFKA_ZOOKEEPER_CONNECT=localhost:2181 \
  -e KAFKA_ADVERTISED_LISTENERS=PLAINTEXT://localhost:9092 \
  -e KAFKA_OFFSETS_TOPIC_REPLICATION_FACTOR=1 \
  -e KAFKA_AUTO_CREATE_TOPICS_ENABLE=true \
  apache/kafka:latest

# Verify both are running
docker ps | grep -E "kafka|zookeeper"
```

### Option 2: System Installation

```bash
# Install Kafka (Ubuntu/Debian)
wget https://downloads.apache.org/kafka/2.13-3.6.0/kafka_2.13-3.6.0.tgz
tar -xzf kafka_2.13-3.6.0.tgz
cd kafka_2.13-3.6.0

# Start Zookeeper
bin/zookeeper-server-start.sh config/zookeeper.properties &

# Start Kafka
bin/kafka-server-start.sh config/server.properties &
```

### Verify Kafka is Running

```bash
# Check if port 9092 is listening
ss -tuln | grep 9092

# Or test connection
python -c "from kafka import KafkaProducer; p = KafkaProducer(bootstrap_servers='localhost:9092'); print('Kafka connected:', p.bootstrap_connected())"
```

## Starting Backend Service

The backend service consumes events from Kafka and stores them in MongoDB:

```bash
cd backend/services/event_service

# Set environment variables
export KAFKA_ENABLED=true
export KAFKA_BOOTSTRAP_SERVERS=localhost:9092
export KAFKA_TOPIC=safety-events
export KAFKA_GROUP_ID=event-service-workers
export MONGODB_URI=mongodb://localhost:27017/
export MONGODB_DB_NAME=safety_compliance

# Start the service
python main.py
# Or with uvicorn directly:
uvicorn main:app --host 0.0.0.0 --port 8001
```

## Kafka Configuration

### Timeout Settings (Fixed)

All Kafka clients now use consistent timeout configurations:

- **session_timeout_ms**: 10000 (10 seconds)
  - How long before broker considers consumer dead
- **request_timeout_ms**: 30000 (30 seconds)
  - Must be larger than session_timeout_ms
  - Timeout for network requests
- **heartbeat_interval_ms**: 3000 (3 seconds)
  - Should be less than session_timeout_ms/3
  - Keeps session alive

### Components Using Kafka

1. **Edge Pipeline Producer** (`edge/device_agent/kafka_producer.py`)
   - Publishes safety events to Kafka
   - Config: `request_timeout_ms=10000`, `delivery_timeout_ms=30000`

2. **Backend Service Consumer** (`backend/services/event_service/main.py`)
   - Consumes events and stores in MongoDB
   - Config: `session_timeout_ms=10000`, `request_timeout_ms=30000`

3. **Gradio App Consumer** (`gradio_app/pipeline/kafka_client.py`)
   - Monitors events for UI updates
   - Config: `session_timeout_ms=10000`, `request_timeout_ms=30000`

## Troubleshooting

### Error: "Request timeout (5000) must be larger than session timeout (10000)"

**Status**: ✅ Fixed
- Updated `gradio_app/pipeline/kafka_client.py` to use `request_timeout_ms=30000`
- Updated `backend/services/event_service/main.py` with explicit timeouts

### Error: "NoBrokersAvailable"

**Cause**: Kafka broker is not running

**Solution**:
1. Start Kafka using Docker (see above)
2. Verify Kafka is listening on port 9092: `ss -tuln | grep 9092`
3. Check Docker containers: `docker ps | grep kafka`

### Backend Service Not Consuming Events

**Check**:
1. Is Kafka running? `docker ps | grep kafka`
2. Is backend service running? `ps aux | grep event_service`
3. Are environment variables set? `echo $KAFKA_ENABLED`
4. Check backend service logs for Kafka connection errors

### Events Not Appearing in MongoDB

**Check**:
1. Backend service is running and connected to Kafka
2. MongoDB is running and accessible
3. Backend service logs show events being consumed
4. Check MongoDB collection: `mongo safety_compliance --eval "db.events.count()"`

## Testing Kafka Pipeline

```bash
# Test end-to-end pipeline
python scripts/test/test_kafka_pipeline.py --test all

# Or manually test:
# 1. Start Kafka
# 2. Start backend service
# 3. Start edge pipeline (via Gradio app)
# 4. Verify events appear in MongoDB
```

## Quick Start Commands

```bash
# Start all services (Kafka + Backend)
# Terminal 1: Start Zookeeper
docker run -d --name zookeeper -p 2181:2181 zookeeper:3.7

# Terminal 2: Start Kafka
docker run -d --name kafka -p 9092:9092 \
  -e KAFKA_ZOOKEEPER_CONNECT=localhost:2181 \
  -e KAFKA_ADVERTISED_LISTENERS=PLAINTEXT://localhost:9092 \
  -e KAFKA_OFFSETS_TOPIC_REPLICATION_FACTOR=1 \
  apache/kafka:latest

# Terminal 3: Start backend service
cd backend/services/event_service
export KAFKA_ENABLED=true
export KAFKA_BOOTSTRAP_SERVERS=localhost:9092
export MONGODB_URI=mongodb://localhost:27017/
python main.py

# Terminal 4: Start Gradio app
python -m gradio_app.run_app
```

## Notes

- Kafka is optional - the system works without it (uses HTTP fallback)
- All components gracefully handle Kafka unavailability
- Timeout configurations are now consistent across all Kafka clients
- Backend service must be started separately (not part of Gradio app)

