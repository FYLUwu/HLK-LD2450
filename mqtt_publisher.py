"""
LD2450 MQTT Publisher - Publishes sensor data via MQTT

Usage:
    from mqtt_publisher import LD2450MQTTPublisher
    
    publisher = LD2450MQTTPublisher(
        broker_host="localhost",
        broker_port=1883,
        topic="home/sensor/ld2450"
    )
    publisher.start()
    
    # Register with data provider
    provider = LD2450DataProvider.get_instance()
    provider.register_callback(publisher.publish_frame)
"""

import json
import threading
from typing import Optional, List
import paho.mqtt.client as mqtt
from ld2450_async.models import SensorFrame, TargetData


class LD2450MQTTPublisher:
    """
    MQTT Publisher for LD2450 sensor data.
    
    Publishes sensor frames to an MQTT broker in JSON format.
    """
    
    def __init__(
        self,
        broker_host: str = "10.11.165.68",
        broker_port: int = 1883,
        topic: str = "home/sensor/ld2450",
        client_id: str = "Mierwald-Pi MQTT:",
        keepalive: int = 60,
        qos: int = 1,
        retain: bool = False,
        username: str = "user",
        password: str = "password"
    ):
        self.broker_host = broker_host
        self.broker_port = broker_port
        self.topic = topic
        self.qos = qos
        self.retain = retain
        
        self._client = mqtt.Client(client_id=client_id)
        
        if username and password:
            self._client.username_pw_set(username, password)
        
        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._connected = False
        
        self._publish_thread: Optional[threading.Thread] = None
        self._running = False
        
    def _on_connect(self, client, userdata, flags, rc, properties=None):
        if rc == 0:
            self._connected = True
            print(f"[MQTT] Connected to {self.broker_host}:{self.broker_port}")
        else:
            print(f"[MQTT] Connection failed with code {rc}")
    
    def _on_disconnect(self, client, userdata, rc, properties=None):
        self._connected = False
        print(f"[MQTT] Disconnected (code {rc})")
    
    def start(self):
        """Connect to MQTT broker and start publisher"""
        try:
            self._client.connect(
                self.broker_host,
                self.broker_port,
                keepalive=60
            )
            self._client.loop_start()
            self._running = True
            print(f"[MQTT] Publisher starting, connecting to {self.broker_host}...")
        except Exception as e:
            print(f"[MQTT] Failed to connect: {e}")
    
    def stop(self):
        """Stop publisher and disconnect"""
        self._running = False
        self._client.loop_stop()
        self._client.disconnect()
        print("[MQTT] Publisher stopped")
    
    def _target_to_dict(self, target: TargetData) -> dict:
        return {
            "x": target.x,
            "y": target.y,
            "speed": target.speed,
            "distance": round(target.distance, 1),
            "angle": round(target.angle, 1)
        }
    
    def _frame_to_dict(self, frame: SensorFrame) -> dict:
        return {
            "timestamp": frame.timestamp,
            "target_count": frame.target_count,
            "targets": [self._target_to_dict(t) for t in frame.targets]
        }
    
    def publish_frame(self, frame: SensorFrame):
        """Callback-compatible method to publish a frame"""
        if not self._connected:
            return
        
        if frame.target_count == 0:
            return
        
        payload = json.dumps(self._frame_to_dict(frame))
        
        try:
            self._client.publish(
                self.topic,
                payload,
                qos=self.qos,
                retain=self.retain
            )
        except Exception as e:
            print(f"[MQTT] Publish error: {e}")
    
    async def publish_frame_async(self, frame: SensorFrame):
        """Async version for use with register_async_callback"""
        self.publish_frame(frame)


def create_mqtt_publisher(
    broker_host: str = "localhost",
    broker_port: int = 1883,
    topic: str = "home/sensor/ld2450",
    **kwargs
) -> LD2450MQTTPublisher:
    """
    Factory function to create and start an MQTT publisher.
    
    Example:
        publisher = create_mqtt_publisher(
            broker_host="mqtt.local",
            topic="sensors/livingroom"
        )
        
        provider = LD2450DataProvider.get_instance()
        provider.register_callback(publisher.publish_frame)
    """
    publisher = LD2450MQTTPublisher(
        broker_host=broker_host,
        broker_port=broker_port,
        topic=topic,
        **kwargs
    )
    publisher.start()
    return publisher


if __name__ == "__main__":
    import asyncio
    from ld2450_async.provider import LD2450DataProvider
    
    print("LD2450 MQTT Publisher Example")
    print("=" * 40)
    
    publisher = create_mqtt_publisher(
        broker_host="localhost",
        topic="test/sensor/ld2450"
    )
    
    provider = LD2450DataProvider.get_instance()
    provider.register_callback(publisher.publish_frame)
    
    task = provider.start_background('/dev/ttyAMA0')
    
    try:
        asyncio.get_event_loop().run_until_complete(asyncio.sleep(3600))
    except KeyboardInterrupt:
        print("\nStopping...")
        provider.stop()
        publisher.stop()
