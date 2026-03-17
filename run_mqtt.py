"""
LD2450 MQTT Example - Publish sensor data to MQTT broker

Usage:
    python3 run_mqtt.py
    
Edit the CONFIG section below to set your MQTT broker and serial port.
"""

import asyncio
from ld2450_async.provider import LD2450DataProvider
from mqtt_publisher import create_mqtt_publisher


# ============================================================================
# CONFIG - Edit these values for your setup
# ============================================================================

MQTT_BROKER = "10.11.165.68"   # Your MQTT broker IP (e.g., Home Assistant)
MQTT_PORT = 1883                # MQTT broker port
MQTT_TOPIC = "10.11.165.68/sensors/ld2450"  # MQTT topic

SERIAL_PORT = "/dev/ttyAMA0"   # Serial port for LD2450 (Linux)
# SERIAL_PORT = "/dev/cu.usbserial-XXX"  # macOS
# SERIAL_PORT = "COM3"                    # Windows

# ============================================================================

async def async_main():
    # Create and start MQTT publisher
    publisher = create_mqtt_publisher(
        broker_host=MQTT_BROKER,
        broker_port=MQTT_PORT,
        topic=MQTT_TOPIC
    )
    
    # Get data provider and start reader first
    provider = LD2450DataProvider.get_instance()
    task = provider.start_background(SERIAL_PORT)
    
    # Give reader time to start before registering callback
    await asyncio.sleep(0.5)
    
    # Register MQTT callback after reader is running
    provider.register_callback(publisher.publish_frame)
    
    print("Running... Press Ctrl+C to stop.")
    print("-" * 50)
    
    # Keep running
    try:
        await asyncio.Event().wait()
    except KeyboardInterrupt:
        print("\nStopping...")
        provider.stop()
        publisher.stop()


def main():
    print("=" * 50)
    print("LD2450 MQTT Publisher")
    print("=" * 50)
    print(f"MQTT:   {MQTT_BROKER}:{MQTT_PORT} -> {MQTT_TOPIC}")
    print(f"Sensor: {SERIAL_PORT}")
    print("-" * 50)
    
    asyncio.run(async_main())


if __name__ == "__main__":
    main()
