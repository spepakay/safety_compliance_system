# MongoDB Connection and Camera Storage

## Issue 1: MongoDB Not Connecting

### Current Status
- **MongoDB Port**: Not listening (port 27017)
- **Docker Container**: `safety_mongodb` exists but is in "Restarting" state (crashing)

### Why MongoDB Connection Fails

1. **MongoDB is not running properly**
   - Docker container is restarting (likely crashing on startup)
   - Port 27017 is not accessible

2. **This is expected behavior**
   - MongoDB is **optional** for the Gradio app
   - The app is designed to work without MongoDB
   - Camera management and pipeline control work independently

### Impact of MongoDB Not Running

**Features that work WITHOUT MongoDB:**
- ✅ Camera management (add/delete cameras)
- ✅ Camera feeds display
- ✅ Pipeline control (start/stop)
- ✅ Video preview in Admin tab

**Features that require MongoDB:**
- ⚠️ Dashboard charts (shows "No data available")
- ⚠️ Real-time alarm monitoring (empty)
- ⚠️ Alarm statistics
- ⚠️ Export to CSV/JSON

### Fixing MongoDB Connection

#### Option 1: Fix Existing Docker Container

```bash
# Check why container is restarting
docker logs safety_mongodb

# Stop and remove the problematic container
docker stop safety_mongodb
docker rm safety_mongodb

# Start fresh MongoDB container
docker run -d \
  --name safety_mongodb \
  -p 27017:27017 \
  -v ~/mongodb_data:/data/db \
  mongo:5.0

# Verify it's running
docker ps | grep safety_mongodb
ss -tuln | grep 27017
```

#### Option 2: Use System MongoDB

```bash
# Install MongoDB
sudo apt-get update
sudo apt-get install -y mongodb

# Start MongoDB
sudo systemctl start mongod
sudo systemctl enable mongod

# Verify
sudo systemctl status mongod
```

#### Option 3: Continue Without MongoDB

The app works fine without MongoDB. You'll just have limited dashboard/alarm features.

## Issue 2: Existing Cameras Showing Up

### Why Cameras Appear

Cameras are stored in **file storage** (not MongoDB), so they persist even when MongoDB is down.

### Camera Storage Location

- **Config**: `camera_storage.type: file`
- **File Path**: `~/.safety_compliance/cameras.json`
- **Full Path**: `/home/pc/.safety_compliance/cameras.json` (expanded from `~`)

### How Cameras Are Loaded

1. On app startup, `_load_cameras_to_streamer()` is called
2. It reads cameras from the JSON file
3. Enabled cameras are automatically added to the frame streamer
4. This happens regardless of MongoDB status

### Viewing/Managing Cameras

**View cameras:**
```bash
cat ~/.safety_compliance/cameras.json
```

**Delete all cameras:**
```bash
echo '{"cameras": []}' > ~/.safety_compliance/cameras.json
```

**Or use the Admin tab in the Gradio UI:**
- Go to "Admin" tab
- View camera list
- Delete cameras using "Camera ID to Delete"

### Camera Storage Types

The app supports two storage types:

1. **File Storage** (default, current)
   - Stores cameras in JSON file
   - Works without MongoDB
   - Persists across app restarts
   - Location: `~/.safety_compliance/cameras.json`

2. **MongoDB Storage** (optional)
   - Stores cameras in MongoDB
   - Requires MongoDB connection
   - Set `camera_storage.type: mongodb` in config

## Summary

### MongoDB Status
- ❌ Not running (container restarting)
- ✅ App works without it (limited features)
- 🔧 Can be fixed by restarting MongoDB container

### Camera Storage
- ✅ Working (using file storage)
- ✅ Cameras persist in `~/.safety_compliance/cameras.json`
- ✅ Independent of MongoDB status
- ✅ Can be managed via Admin tab or directly editing JSON file

## Quick Fixes

### To Fix MongoDB:
```bash
docker stop safety_mongodb
docker rm safety_mongodb
docker run -d --name safety_mongodb -p 27017:27017 mongo:5.0
```

### To Clear All Cameras:
```bash
echo '{"cameras": []}' > ~/.safety_compliance/cameras.json
```

### To View Current Cameras:
```bash
cat ~/.safety_compliance/cameras.json | python3 -m json.tool
```

