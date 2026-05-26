# The Producer: Simulating the AI (`producer.py`)

## What is this module?
Because we don't have a real AI camera hooked up to your laptop right now, we need to fake it. This Python script pretends to be an AI camera. 

## How it works (Step-by-Step)
1. **The Setup**: It loads `VIOLATION_TYPES` (like "No Helmet") and `LOCATION_IDS` (like "Zone-A").
2. **Connecting to Kafka**: `get_producer()` establishes a direct line to our Kafka server.
3. **Making up data**: The `simulate_violation()` function is the core fake-out. Every few seconds, it randomly picks a violation type, a location, and stamps it with the current time. It formats this into a JSON structure (which is just a standardized dictionary format computers like to read).
4. **Sending it out**: Inside the `while True:` loop, it takes that fake data and uses `producer.send()` to throw it into the Kafka topic named `safety_violations`. 
5. **Waiting**: It goes to sleep for a random interval (2 to 5 seconds) to mimic real-world unpredictability, and then wakes up to do it again.

## In the real world...
If this was production, this code would literally sit inside the smart camera or edge device. Instead of `simulate_violation()`, it would have code saying: "Did the AI prediction say `confidence > 0.9` for `no_helmet`? If yes, send an event to Kafka."
