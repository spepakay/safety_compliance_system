# The Consumer: Handling the Data (`consumer.py`)

## What is this module?
This is the backend server worker. Its entire job in life is to wait for messages from Kafka and put them exactly where they belong so your dashboard or web app can look them up later.

## How it works (Step-by-Step)

### 1. Booting Up & Connections
At the very top of the script, it defines the usernames, passwords, and addresses for the three services it needs to talk to: Kafka, MongoDB, and MinIO.

### 2. The Bucket Check (`ensure_bucket_exists()`)
Before doing anything, it looks at MinIO and says, "Do I have a folder (bucket) called 'violations' to put pictures in?" If not, it creates it.

### 3. Listening to the Radio (`get_consumer()`)
It creates a `KafkaConsumer`. Think of this as tuning a radio to a specific frequency (the `safety_violations` topic). Whenever the radio plays a song (receives an event), this script hears it.

### 4. Processing the Data (The `for message in consumer:` loop)
This is an infinite loop that runs every time an event arrives.
- **Uploading the Image**: When an event arrives, it calls `upload_placeholder_image()`. Right now, since we have no real images, it just creates a fake text file of bits and uploads it to MinIO. MinIO replies with a URL showing exactly where that picture was saved.
- **Combining the Data**: It takes that MinIO URL and stamps it *onto the original event text*. So now the text says "Worker had no helmet, and here is the link to the picture proving it."
- **Saving the Text**: Finally, it calls `collection.insert_one(event)`, taking all the text data and shoving it into MongoDB.

Now, a frontend dashboard can effortlessly query MongoDB to list all violations, and use the URL to instantly fetch the image from MinIO and display it to the security guard!
