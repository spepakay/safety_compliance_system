# MongoDB Setup Guide

MongoDB is required for the Safety Compliance System to store alerts and video clips.

## Quick Install Options

### Option 1: Automated Installer (Ubuntu/Debian) ⭐ Recommended

```bash
./scripts/install_mongodb.sh
```

This script will:
- Install MongoDB 7.0
- Start the MongoDB service
- Enable auto-start on boot
- Optionally create the safety_compliance database

### Option 2: Docker (All Platforms) 🐳 Easy Alternative

```bash
./scripts/start_mongodb_docker.sh
```

Benefits:
- No system-wide installation needed
- Easy to start/stop/remove
- Data persisted in `~/.mongodb_data`
- Automatic restart on reboot

### Option 3: Manual Installation

#### Ubuntu 20.04/22.04

```bash
# Import MongoDB public GPG key
curl -fsSL https://www.mongodb.org/static/pgp/server-7.0.asc | \
    sudo gpg --dearmor -o /usr/share/keyrings/mongodb-server-7.0.gpg

# Add MongoDB repository
echo "deb [ arch=amd64,arm64 signed-by=/usr/share/keyrings/mongodb-server-7.0.gpg ] https://repo.mongodb.org/apt/ubuntu $(lsb_release -cs)/mongodb-org/7.0 multiverse" | \
    sudo tee /etc/apt/sources.list.d/mongodb-org-7.0.list

# Update and install
sudo apt-get update
sudo apt-get install -y mongodb-org

# Start MongoDB
sudo systemctl start mongod
sudo systemctl enable mongod
```

#### macOS

```bash
# Install via Homebrew
brew tap mongodb/brew
brew install mongodb-community

# Start MongoDB
brew services start mongodb-community

# Verify
brew services list | grep mongodb
```

#### Windows

Download and install from: https://www.mongodb.com/try/download/community

## Verification

### Check MongoDB is Running

```bash
# System installation
sudo systemctl status mongod

# Docker installation
docker ps | grep safety_mongodb

# Process check
pgrep -x mongod
```

### Test Connection

```bash
# Using Python
python -c "from pymongo import MongoClient; client = MongoClient('mongodb://localhost:27017/'); print('✓ MongoDB connected')"

# Using mongosh (MongoDB shell)
mongosh --eval "db.version()"
```

## Configuration for Safety System

The default configuration in `configs/system_config.yaml`:

```yaml
database:
  host: 'localhost'
  port: 27017
  db_name: 'safety_compliance'
```

### Custom Configuration

If MongoDB is on a different host or port:

```yaml
database:
  host: 'your-mongodb-host'  # e.g., 192.168.1.100
  port: 27017
  db_name: 'safety_compliance'
  # Optional authentication
  username: 'admin'
  password: 'your-password'
```

## MongoDB Management

### System Installation

```bash
# Start
sudo systemctl start mongod

# Stop
sudo systemctl stop mongod

# Restart
sudo systemctl restart mongod

# Status
sudo systemctl status mongod

# View logs
sudo tail -f /var/log/mongodb/mongod.log

# Connect to shell
mongosh
```

### Docker Installation

```bash
# Start
docker start safety_mongodb

# Stop
docker stop safety_mongodb

# Restart
docker restart safety_mongodb

# Status
docker ps | grep safety_mongodb

# View logs
docker logs safety_mongodb

# Connect to shell
docker exec -it safety_mongodb mongosh

# Remove container (keeps data)
docker rm safety_mongodb

# Remove container and data
docker rm safety_mongodb
rm -rf ~/.mongodb_data
```

## Database Structure

The Safety Compliance System uses these collections:

### `alerts` Collection
Stores safety alerts with video clips:
```javascript
{
  _id: ObjectId,
  timestamp: ISODate,
  camera_id: String,
  alert_type: String,      // "ppe_violation", "smoke_fire", "unsafe_action"
  severity: String,        // "low", "medium", "high", "critical"
  details: Object,
  video_clip: Binary,      // 3-second clip
  status: String,          // "pending", "confirmed", "false_alarm"
  notes: String
}
```

### `cameras` Collection
Stores camera configurations:
```javascript
{
  _id: ObjectId,
  camera_id: String,
  rtsp_url: String,
  location: String,
  ppe_required: Array,
  enable_smoke_fire: Boolean,
  semantic_map_path: String
}
```

## Accessing the Database

### Using MongoDB Shell

```bash
# Connect
mongosh

# Switch to safety_compliance database
use safety_compliance

# List collections
show collections

# Query alerts
db.alerts.find().limit(5).pretty()

# Count alerts
db.alerts.countDocuments()

# Find by camera
db.alerts.find({camera_id: "camera_1"})

# Find by status
db.alerts.find({status: "pending"})

# Delete old alerts (older than 30 days)
db.alerts.deleteMany({
  timestamp: {
    $lt: new Date(Date.now() - 30*24*60*60*1000)
  }
})
```

### Using Python

```python
from pymongo import MongoClient
from datetime import datetime, timedelta

# Connect
client = MongoClient('mongodb://localhost:27017/')
db = client['safety_compliance']

# Get all pending alerts
alerts = db.alerts.find({'status': 'pending'})
for alert in alerts:
    print(alert)

# Update alert status
db.alerts.update_one(
    {'_id': alert_id},
    {'$set': {'status': 'false_alarm', 'notes': 'Steam, not smoke'}}
)

# Count alerts by type
pipeline = [
    {'$group': {'_id': '$alert_type', 'count': {'$sum': 1}}}
]
results = list(db.alerts.aggregate(pipeline))
print(results)
```

## Performance Tuning

### For Production

Create indexes for faster queries:

```javascript
// In mongosh
use safety_compliance

// Index on timestamp for time-based queries
db.alerts.createIndex({timestamp: -1})

// Index on camera_id
db.alerts.createIndex({camera_id: 1})

// Index on status
db.alerts.createIndex({status: 1})

// Compound index for common queries
db.alerts.createIndex({camera_id: 1, timestamp: -1})
```

### Memory Settings

For high-volume deployments, adjust MongoDB settings:

Edit `/etc/mongod.conf` (system installation):
```yaml
storage:
  wiredTiger:
    engineConfig:
      cacheSizeGB: 4  # Adjust based on available RAM
```

## Backup and Restore

### Backup

```bash
# System installation
mongodump --db safety_compliance --out /backup/mongodb/

# Docker installation
docker exec safety_mongodb mongodump --db safety_compliance --out /data/backup/
```

### Restore

```bash
# System installation
mongorestore --db safety_compliance /backup/mongodb/safety_compliance/

# Docker installation
docker exec safety_mongodb mongorestore --db safety_compliance /data/backup/safety_compliance/
```

## Troubleshooting

### Port Already in Use

```bash
# Check what's using port 27017
sudo lsof -i :27017

# Kill the process
sudo kill -9 <PID>
```

### Permission Denied

```bash
# Fix MongoDB data directory permissions
sudo chown -R mongodb:mongodb /var/lib/mongodb
sudo chmod -R 755 /var/lib/mongodb
```

### Connection Refused

1. Check MongoDB is running: `sudo systemctl status mongod`
2. Check firewall: `sudo ufw status`
3. Check MongoDB logs: `sudo tail -100 /var/log/mongodb/mongod.log`

### Docker MongoDB Not Starting

```bash
# Check Docker logs
docker logs safety_mongodb

# Remove and recreate
docker rm -f safety_mongodb
./scripts/start_mongodb_docker.sh
```

## Development vs Production

### Development (Docker is fine)
```bash
./scripts/start_mongodb_docker.sh
```

### Production (System installation recommended)
```bash
./scripts/install_mongodb.sh
```

Then configure:
- Authentication
- SSL/TLS
- Firewall rules
- Backup schedule
- Monitoring

## Alternative: MongoDB Atlas (Cloud)

For cloud deployments, consider MongoDB Atlas:

1. Sign up at https://www.mongodb.com/cloud/atlas
2. Create a free cluster
3. Get connection string
4. Update `configs/system_config.yaml`:

```yaml
database:
  connection_string: 'mongodb+srv://user:password@cluster.mongodb.net/safety_compliance'
```

## Summary

For most users:
- **Development**: Use Docker → `./scripts/start_mongodb_docker.sh`
- **Production (Ubuntu)**: System install → `./scripts/install_mongodb.sh`
- **Production (macOS)**: Homebrew → `brew install mongodb-community`
- **Cloud**: MongoDB Atlas

All methods work with the Safety Compliance System. Choose based on your deployment needs.
