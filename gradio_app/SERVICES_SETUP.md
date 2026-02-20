# Services Setup Guide

## MongoDB Setup

MongoDB is optional but recommended for alarm storage and analysis. The app works without it but with limited functionality.

### Option 1: Docker (Recommended)

```bash
# Start MongoDB in Docker
docker run -d \
  --name safety_mongodb \
  -p 27017:27017 \
  -v ~/mongodb_data:/data/db \
  mongo:5.0

# Verify it's running
docker ps | grep safety_mongodb
```

### Option 2: System Installation

```bash
# Ubuntu/Debian
sudo apt-get update
sudo apt-get install -y mongodb

# Start MongoDB
sudo systemctl start mongod
sudo systemctl enable mongod

# Verify
sudo systemctl status mongod
```

### Verify Connection

```bash
# Test connection
python -c "from pymongo import MongoClient; c = MongoClient('localhost', 27017); print('Connected:', c.server_info())"
```

### Configuration

The app is configured to connect to MongoDB at `localhost:27017` by default. If MongoDB is not running:
- Dashboard will show "No data available"
- Real-time monitor will be empty
- Export features will be disabled
- **Camera feeds and pipeline control will still work**

## Kafka Setup (Optional)

Kafka is optional. The pipeline will use HTTP fallback if Kafka is not available.

### Option 1: Docker (Recommended)

```bash
# Start Zookeeper
docker run -d --name zookeeper -p 2181:2181 zookeeper:3.7

# Start Kafka
docker run -d \
  --name kafka \
  -p 9092:9092 \
  -e KAFKA_ZOOKEEPER_CONNECT=localhost:2181 \
  -e KAFKA_ADVERTISED_LISTENERS=PLAINTEXT://localhost:9092 \
  -e KAFKA_OFFSETS_TOPIC_REPLICATION_FACTOR=1 \
  apache/kafka:latest

# Verify
docker ps | grep kafka
```

### Option 2: Disable Kafka

If you don't want to use Kafka, edit `gradio_app/config/app_config.yaml`:

```yaml
kafka:
  enabled: false  # Disable Kafka
  bootstrap_servers: localhost:9092
  topic: safety-events
```

### Verify Connection

```bash
# Test Kafka connection
python -c "from kafka import KafkaProducer; p = KafkaProducer(bootstrap_servers='localhost:9092'); print('Connected')"
```

## Current Status

### Without MongoDB
- ✅ Camera management works
- ✅ Camera feeds work
- ✅ Pipeline control works
- ⚠️ Dashboard shows "No data available"
- ⚠️ Real-time monitor is empty
- ⚠️ Export features disabled

### Without Kafka
- ✅ Pipeline works (uses HTTP fallback)
- ✅ Events are stored via HTTP
- ⚠️ Kafka event monitoring disabled
- ⚠️ Some Kafka connection errors in logs (harmless)

## Quick Start Services

### Start Both Services (Docker)

```bash
# MongoDB
docker run -d --name safety_mongodb -p 27017:27017 mongo:5.0

# Kafka (requires Zookeeper)
docker run -d --name zookeeper -p 2181:2181 zookeeper:3.7
docker run -d --name kafka -p 9092:9092 \
  -e KAFKA_ZOOKEEPER_CONNECT=localhost:2181 \
  -e KAFKA_ADVERTISED_LISTENERS=PLAINTEXT://localhost:9092 \
  apache/kafka:latest
```

### Stop Services

```bash
# Stop and remove containers
docker stop safety_mongodb kafka zookeeper
docker rm safety_mongodb kafka zookeeper
```

## Troubleshooting

### MongoDB Connection Refused

**Symptom**: `Connection refused` error

**Solutions**:
1. Check if MongoDB is running: `docker ps | grep mongo` or `sudo systemctl status mongod`
2. Check port: `netstat -tuln | grep 27017`
3. Start MongoDB (see above)
4. App will work without MongoDB (limited features)

### Kafka Connection Refused

**Symptom**: `NoBrokersAvailable` or connection errors

**Solutions**:
1. Check if Kafka is running: `docker ps | grep kafka`
2. Check Zookeeper is running (required for Kafka)
3. Start Kafka (see above)
4. Or disable Kafka in config: `kafka.enabled: false`
5. Pipeline will use HTTP fallback automatically

### Services Not Required

Both MongoDB and Kafka are **optional**. The app is designed to work without them:
- **Camera feeds**: Work independently
- **Pipeline control**: Works independently
- **Admin interface**: Works independently
- **Dashboard/Real-time**: Require MongoDB for alarm data

The app will show appropriate messages when services are unavailable.

