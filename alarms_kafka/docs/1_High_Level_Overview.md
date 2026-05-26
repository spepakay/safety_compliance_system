# High Level Overview: Warehouse Safety Compliance System

## What is this system doing?
Imagine a smart warehouse. We have security cameras installed everywhere, and those cameras are running AI models. The AI's job is to watch the workers and immediately identify if someone is doing something unsafe—like walking into an unauthorized zone without a helmet or driving a forklift too fast.

This codebase is a **Proof of Concept (POC)** that simulates how we would capture that information and store it securely for reporting.

### The Problem it Solves
When the AI detects a violation, we need a way to reliably transport that information (who, what, where, and a picture) from the camera to our main servers without losing data. 

### The Solution Flow
1. **The AI (Producer)**: Every time a violation is seen, it creates a small digital envelope containing the details (e.g., "Worker at Dock 1 was seen with no helmet").
2. **The Post Office (Kafka)**: The AI drops this envelope into Kafka. Kafka is essentially a high-speed post office that promises not to lose the envelope. 
3. **The Data Entry Clerk (Consumer)**: A separate program constantly waits at the "post office". As soon as an envelope arrives, it rips it open.
4. **Filing Cabinets (MongoDB & MinIO)**: 
   - It takes the *written details* (text) and files it into **MongoDB** (our text database). 
   - It takes the *photo* attached and files it into **MinIO** (our file/image storage database).

By breaking the system into these pieces, we can have 1,000 cameras all throwing messages into the postbox at once, and our system won't crash because Kafka safely holds them in line until the Consumer is ready to read them.
