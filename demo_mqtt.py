"""
LD2450 MQTT Demo - Simulated sensor data for testing MQTT without hardware

Usage:
    python3 demo_mqtt.py
"""

import asyncio
import random
import time
import json
from mqtt_publisher import LD2450MQTTPublisher


async def simulate_sensor_data(publisher: LD2450MQTTPublisher):
    """Simulates LD2450 sensor data and publishes to MQTT"""
    
    print("Simulating sensor data... (Press Ctrl+C to stop)")
    print("-" * 50)
    
    while True:
        # Simulate random targets (0-3 targets)
        target_count = random.randint(0, 3)
        targets = []
        
        for i in range(target_count):
            target = {
                "x": random.randint(-3000, 3000),
                "y": random.randint(500, 6000),
                "speed": random.randint(-100, 100),
                "distance": 0,  # Will be calculated
                "angle": 0      # Will be calculated
            }
            
            # Calculate distance and angle
            target["distance"] = (target["x"]**2 + target["y"]**2) ** 0.5
            target["angle"] = 0 if target["y"] == 0 else (target["x"] / target["y"]) * 57.2958
            
            targets.append(target)
        
        # Create frame
        frame_data = {
            "timestamp": time.time(),
            "target_count": target_count,
            "targets": targets
        }
        
        # Publish to MQTT
        if publisher._connected:
            publisher._client.publish(
                publisher.topic,
                json.dumps(frame_data),
                qos=publisher.qos
            )
            print(f"Published: {target_count} target(s)")
        
        await asyncio.sleep(1)  # Publish every second


async def main():
    print("=" * 50)
    print("LD2450 MQTT Demo (Simulated)")
    print("=" * 50)
    print("Publishing fake sensor data to MQTT broker")
    print("-" * 50)
    
    # Create publisher
    publisher = LD2450MQTTPublisher(
        broker_host="10.11.165.68",
        broker_port=1883,
        topic="sensor/ld2450",
        username="user",    # Set your MQTT username
        password="password"     # Set your MQTT password
    )
    
    publisher.start()
    
    # Wait for connection
    await asyncio.sleep(2)
    
    if not publisher._connected:
        print("ERROR: Could not connect to MQTT broker!")
        print("Check if broker is running at 10.11.165.68:1883")
        return
    
    # Start simulation
    await simulate_sensor_data(publisher)


if __name__ == "__main__":
    asyncio.run(main())
