"""
Zone Management System für HLK-LD2450 Sensor

Dieses Paket stellt ein komplettes Zone-Management-System bereit:
- Zonen-Definition und Persistenz
- Occupancy-Tracking
- MQTT Integration
- Web-Interface für Konfiguration
"""

from .models import Zone, ZoneOccupancy, MQTTConfig

__all__ = ['Zone', 'ZoneOccupancy', 'MQTTConfig']
