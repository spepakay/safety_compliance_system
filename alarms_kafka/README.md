# Warehouse Safety Compliance System (POC)

This is a proof-of-concept for a safety violation tracking system using Kafka, MongoDB, and MinIO.

## Prerequisites
- Docker and Docker Compose
- Python 3.8+

## Setup & Run Locally

1. **Start the Infrastructure**
   ```bash
   docker-compose up -d
   ```
   This spins up Kafka (in KRaft mode, no Zookeeper needed), MongoDB, and MinIO. A setup routine also automatically creates a `violations` bucket in MinIO.

2. **Install Python Dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Start the Consumer (Event Handler)**
   In a new terminal:
   ```bash
   python consumer.py
   ```
   *The consumer will start and wait for new violation events on the topic.*

4. **Start the Producer (Simulator)**
   In another terminal:
   ```bash
   python producer.py
   ```
   *The producer will generate and push random safety violation events every few seconds.*

## Switching to a Cloud Environment

This POC is designed to be cloud-ready and configuration-driven. You can swap out the local infrastructure for managed cloud services (e.g., AWS MSK, Confluent Cloud, MongoDB Atlas, Amazon S3) without modifying the Python code, simply by setting environment variables before running the scripts.

### Environment Variables

**Producer:**
- `KAFKA_BOOTSTRAP_SERVERS`: Comma-separated list of Kafka broker URLs. (Default: `localhost:9092`)
- `KAFKA_TOPIC`: Topic name for violations. (Default: `safety_violations`)

*Example for Confluent Cloud or AWS MSK:*
```bash
export KAFKA_BOOTSTRAP_SERVERS="<your-cluster>.confluent.cloud:9092"
export KAFKA_TOPIC="production_safety_violations"
python producer.py
```
*(Note: If the cloud requires SASL/SSL credentials, you would add standard `security_protocol` config to your `KafkaProducer` instantiation, but the bootstrapping remains environment-driven.)*

**Consumer:**
- **Kafka Connection:**
  - `KAFKA_BOOTSTRAP_SERVERS` (Default: `localhost:9092`)
  - `KAFKA_TOPIC` (Default: `safety_violations`)
  - `KAFKA_GROUP_ID` (Default: `safety_group`)

- **MongoDB Connection:**
  - `MONGO_URI`: The MongoDB deployment connection string URI. (Default: `mongodb://localhost:27017/`)
  - `MONGO_DB_NAME`: Database name. (Default: `warehouse_safety`)
  - `MONGO_COLLECTION_NAME`: Collection name. (Default: `violations`)

- **MinIO / S3 Connection:**
  - `MINIO_ENDPOINT`: Endpoint URL without `http://` or `https://`. For AWS S3, use e.g., `s3.amazonaws.com`.
  - `MINIO_ACCESS_KEY`: AWS Access Key or MinIO Root User.
  - `MINIO_SECRET_KEY`: AWS Secret Key or MinIO Root Password.
  - `MINIO_BUCKET`: Bucket name.
  
*Example running Consumer against Cloud Services:*
```bash
export KAFKA_BOOTSTRAP_SERVERS="pkc-xxxx.us-east-1.aws.confluent.cloud:9092"
export MONGO_URI="mongodb+srv://<user>:<password>@cluster.mongodb.net/"
export MINIO_ENDPOINT="s3.amazonaws.com"
export MINIO_ACCESS_KEY="AKIAXXXXXXXXXXXXXXX"
export MINIO_SECRET_KEY="xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"

python consumer.py
```
