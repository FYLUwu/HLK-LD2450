"""
MQTT Publisher für Sensor- und Zonen-Daten

Veröffentlicht Target-Positionen und Zone-Occupancy über MQTT.
Arbeitet vollständig async und nicht-blockierend.
"""

import asyncio
import json
from typing import List, Optional
import time

try:
    import asyncio_mqtt as aiomqtt
except ImportError:
    # Fallback für ältere Versionen
    try:
        import aiomqtt
    except ImportError:
        aiomqtt = None

from .models import MQTTConfig, ZoneOccupancy
from ld2450_async.models import TargetData


class MQTTPublisher:
    """
    Async MQTT Publisher für Sensor- und Zonen-Daten.
    
    Veröffentlicht:
    - Target-Positionen: sensors/hlk-2450/target_0, target_1, target_2
    - Zone-Occupancy: sensors/hlk-2450/zones/zone_X (true/false)
    
    Verwendet async MQTT Client (asyncio-mqtt) für nicht-blockierende I/O.
    Publiziert Target-Daten mit konfigurierbarem Interval (default 500ms).
    Zone-Updates werden nur bei Statusänderung gesendet.
    
    Example:
        config = MQTTConfig(
            broker_host="localhost",
            broker_port=1883,
            base_topic="sensors/hlk-2450"
        )
        
        publisher = MQTTPublisher(config)
        await publisher.connect()
        
        # Targets publizieren
        targets = [TargetData(x=100, y=2000, speed=0, distance_resolution=0)]
        await publisher.publish_targets(targets)
        
        # Zone-Status publizieren
        occupancy = ZoneOccupancy(zone_id=1, occupied=True)
        await publisher.publish_zone_occupancy(occupancy)
    """
    
    def __init__(self, config: MQTTConfig, update_interval: float = 0.5):
        """
        Initialisiert den MQTT Publisher.
        
        Args:
            config: MQTT Konfiguration
            update_interval: Interval für Target-Updates in Sekunden
        """
        self.config = config
        self.update_interval = update_interval
        self._client: Optional[aiomqtt.Client] = None
        self._running = False
        self._publish_task: Optional[asyncio.Task] = None
        self._current_targets: List[TargetData] = []
        self._last_publish_time = 0
        self._lock = asyncio.Lock()
        
        if aiomqtt is None:
            raise ImportError(
                "asyncio-mqtt is required for MQTT support. "
                "Install with: pip install asyncio-mqtt"
            )
    
    # =========================================================================
    # CONNECTION MANAGEMENT
    # =========================================================================
    
    async def connect(self):
        """
        Stellt Verbindung zum MQTT Broker her.
        
        Raises:
            Exception: Wenn Verbindung fehlschlägt
        """
        try:
            # Client konfigurieren
            client_kwargs = {
                'hostname': self.config.broker_host,
                'port': self.config.broker_port,
                'client_id': self.config.client_id,
            }
            
            # Optional: Username/Password
            if self.config.username:
                client_kwargs['username'] = self.config.username
            if self.config.password:
                client_kwargs['password'] = self.config.password
            
            self._client = aiomqtt.Client(**client_kwargs)
            await self._client.__aenter__()
            self._running = True
            
            print(f"✓ MQTT connected to {self.config.broker_host}:{self.config.broker_port}")
            
        except Exception as e:
            print(f"✗ MQTT connection failed: {e}")
            raise
    
    async def disconnect(self):
        """
        Trennt die Verbindung zum MQTT Broker.
        """
        self._running = False
        
        if self._publish_task:
            self._publish_task.cancel()
            try:
                await self._publish_task
            except asyncio.CancelledError:
                pass
        
        if self._client:
            try:
                await self._client.__aexit__(None, None, None)
            except:
                pass
            self._client = None
            print("✓ MQTT disconnected")
    
    @property
    def is_connected(self) -> bool:
        """Prüft ob Verbindung besteht"""
        return self._running and self._client is not None
    
    # =========================================================================
    # TARGET PUBLISHING
    # =========================================================================
    
    async def publish_targets(self, targets: List[TargetData]):
        """
        Publiziert Target-Positionen zu MQTT Topics.
        
        Publiziert zu: {base_topic}/target_0, target_1, target_2
        
        Format:
        {
            "x": 100,
            "y": 2000,
            "speed": -50,
            "distance": 2002.5,
            "angle": 2.9,
            "timestamp": 1234567890.123
        }
        
        Args:
            targets: Liste der zu publizierenden Targets (max 3)
        """
        if not self.is_connected:
            return
        
        current_time = time.time()
        
        # Alle 3 Target-Slots publizieren
        for i in range(3):
            topic = f"{self.config.base_topic}/target_{i}"
            
            if i < len(targets) and targets[i].is_valid:
                # Target existiert und ist gültig
                target = targets[i]
                payload = {
                    'x': target.x,
                    'y': target.y,
                    'speed': target.speed,
                    'distance': round(target.distance, 2),
                    'angle': round(target.angle, 2),
                    'timestamp': current_time
                }
            else:
                # Kein Target oder ungültig -> null senden
                payload = None
            
            try:
                await self._client.publish(
                    topic,
                    payload=json.dumps(payload),
                    qos=self.config.qos,
                    retain=self.config.retain
                )
            except Exception as e:
                print(f"MQTT publish error (targets): {e}")
    
    def update_targets(self, targets: List[TargetData]):
        """
        Aktualisiert die zu publizierenden Targets (non-blocking).
        
        Diese Methode ist nicht-blockierend und speichert nur
        die Targets zwischen. Das Publishing erfolgt durch
        start_background_publishing().
        
        Args:
            targets: Die aktuellen Targets
        """
        self._current_targets = targets
    
    async def start_background_publishing(self):
        """
        Startet kontinuierliches Publishing im Hintergrund.
        
        Publiziert Targets periodisch gemäß update_interval.
        Läuft bis stop() oder disconnect() aufgerufen wird.
        
        Diese Methode blockiert! Verwenden Sie sie als Task:
        task = asyncio.create_task(publisher.start_background_publishing())
        """
        self._running = True
        
        while self._running:
            try:
                current_time = time.time()
                time_since_last = current_time - self._last_publish_time
                
                # Interval erreicht?
                if time_since_last >= self.update_interval:
                    await self.publish_targets(self._current_targets)
                    self._last_publish_time = current_time
                
                # Kurze Pause
                await asyncio.sleep(0.1)
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                print(f"Error in background publishing: {e}")
                await asyncio.sleep(1)  # Bei Fehler länger warten
    
    # =========================================================================
    # ZONE PUBLISHING
    # =========================================================================
    
    async def publish_zone_occupancy(self, occupancy: ZoneOccupancy):
        """
        Publiziert Zone-Occupancy Status.
        
        Publiziert zu: {base_topic}/zones/zone_{id}
        Payload: "true" oder "false"
        
        Args:
            occupancy: Der zu publizierende Occupancy-Status
        """
        if not self.is_connected:
            return
        
        topic = f"{self.config.base_topic}/zones/zone_{occupancy.zone_id}"
        payload = "true" if occupancy.occupied else "false"
        
        try:
            await self._client.publish(
                topic,
                payload=payload,
                qos=self.config.qos,
                retain=self.config.retain
            )
        except Exception as e:
            print(f"MQTT publish error (zone): {e}")
    
    async def publish_zone_occupancy_detailed(self, occupancy: ZoneOccupancy):
        """
        Publiziert detaillierten Zone-Occupancy Status.
        
        Publiziert zu: {base_topic}/zones/zone_{id}/detailed
        
        Format:
        {
            "zone_id": 1,
            "occupied": true,
            "target_count": 2,
            "target_ids": [0, 2],
            "timestamp": 1234567890.123
        }
        
        Args:
            occupancy: Der zu publizierende Occupancy-Status
        """
        if not self.is_connected:
            return
        
        topic = f"{self.config.base_topic}/zones/zone_{occupancy.zone_id}/detailed"
        payload = json.dumps(occupancy.to_dict())
        
        try:
            await self._client.publish(
                topic,
                payload=payload,
                qos=self.config.qos,
                retain=self.config.retain
            )
        except Exception as e:
            print(f"MQTT publish error (zone detailed): {e}")
    
    # =========================================================================
    # UTILITIES
    # =========================================================================
    
    async def publish_status(self, status: str):
        """
        Publiziert System-Status.
        
        Args:
            status: Status-String (z.B. "online", "offline")
        """
        if not self.is_connected:
            return
        
        topic = f"{self.config.base_topic}/status"
        try:
            await self._client.publish(
                topic,
                payload=status,
                qos=self.config.qos,
                retain=True  # Status immer retained
            )
        except Exception as e:
            print(f"MQTT publish error (status): {e}")
