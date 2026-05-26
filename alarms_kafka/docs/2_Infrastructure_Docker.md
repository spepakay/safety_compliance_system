# Infrastructure: The Docker Environment (`docker-compose.yml`)

Instead of installing three different heavy databases manually on your laptop, we use **Docker**. Docker essentially spins up "miniature computers" (called containers) inside your machine. 

This file defines three miniature computers working together:

### 1. Kafka (The Message Broker)
- **What it is**: A high-volume message queue.
- **Why we use it**: If thousands of cameras detect violations at the exact same second, directly saving them to a database might crash the database. Kafka acts as a shock absorber. It accepts all the messages instantly, holds them safely in a queue, and lets the rest of the system read them at its own pace.
- **Layman's term**: The Post Office holding area.

### 2. MongoDB (The Metadata Database)
- **What it is**: A NoSQL document database.
- **Why we use it**: It is designed to store JSON (text data in curly braces). When an event comes in with text details like `{"violation_type": "No Helmet"}`, MongoDB provides a fast, searchable place to keep that text.
- **Layman's term**: The textual filing cabinet.

### 3. MinIO (The Object Storage)
- **What it is**: An "S3-compatible" file storage system.
- **Why we use it**: Databases like MongoDB are bad at storing large raw files like videos or images. MinIO is designed *specifically* to hold raw files (objects). In the real world, you would use Amazon AWS S3, but MinIO gives us a perfect clone of Amazon S3 that we can run locally and free of charge.
- **Layman's term**: The photo album / hard drive.
