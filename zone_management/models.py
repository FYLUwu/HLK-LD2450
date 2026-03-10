"""
Datenmodelle für Zone Management

Dieses Modul enthält die Datenklassen zur Repräsentation
von Zonen und Zonen-Occupancy-Status.
"""

from dataclasses import dataclass, field
from typing import List, Optional
import time


@dataclass
class Zone:
    """
    Repräsentiert eine rechteckige Überwachungszone.
    
    Eine Zone definiert einen rechteckigen Bereich im Koordinatensystem
    des LD2450 Sensors. Sie kann verwendet werden um zu prüfen ob sich
    Ziele innerhalb dieser Zone befinden.
    
    Koordinatensystem:
        - X-Achse: horizontal (mm), positiv nach rechts
        - Y-Achse: Tiefe (mm), positiv nach vorne
        - Ursprung (0,0) ist am Sensor
    
    Attributes:
        id: Eindeutige ID der Zone
        name: Beschreibender Name der Zone
        x_min: Minimale X-Koordinate (linker Rand) in mm
        x_max: Maximale X-Koordinate (rechter Rand) in mm
        y_min: Minimale Y-Koordinate (näher zum Sensor) in mm
        y_max: Maximale Y-Koordinate (weiter vom Sensor) in mm
        enabled: Ob die Zone aktiv ist
    
    Example:
        # Zone 1m x 1m, 2m vor dem Sensor, zentriert
        zone = Zone(
            id=1,
            name="Eingang",
            x_min=-500,  # 50cm links
            x_max=500,   # 50cm rechts
            y_min=1500,  # 1.5m Entfernung
            y_max=2500,  # 2.5m Entfernung
            enabled=True
        )
    """
    
    id: int
    name: str
    x_min: int  # mm
    x_max: int  # mm
    y_min: int  # mm
    y_max: int  # mm
    enabled: bool = True
    
    @property
    def width(self) -> int:
        """Breite der Zone in mm"""
        return self.x_max - self.x_min
    
    @property
    def height(self) -> int:
        """Höhe (Tiefe) der Zone in mm"""
        return self.y_max - self.y_min
    
    @property
    def center_x(self) -> float:
        """X-Koordinate des Zonenmittelpunkts in mm"""
        return (self.x_min + self.x_max) / 2
    
    @property
    def center_y(self) -> float:
        """Y-Koordinate des Zonenmittelpunkts in mm"""
        return (self.y_min + self.y_max) / 2
    
    @property
    def area(self) -> int:
        """Fläche der Zone in mm²"""
        return self.width * self.height
    
    def contains_point(self, x: int, y: int) -> bool:
        """
        Prüft ob ein Punkt innerhalb der Zone liegt.
        
        Args:
            x: X-Koordinate in mm
            y: Y-Koordinate in mm
        
        Returns:
            bool: True wenn Punkt in Zone liegt
        """
        return (self.x_min <= x <= self.x_max and 
                self.y_min <= y <= self.y_max)
    
    def to_dict(self) -> dict:
        """
        Konvertiert die Zone in ein Dictionary (für JSON/API).
        
        Returns:
            dict: Zone als Dictionary
        """
        return {
            'id': self.id,
            'name': self.name,
            'x_min': self.x_min,
            'x_max': self.x_max,
            'y_min': self.y_min,
            'y_max': self.y_max,
            'enabled': self.enabled,
            'width': self.width,
            'height': self.height,
            'center_x': self.center_x,
            'center_y': self.center_y,
            'area': self.area
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> 'Zone':
        """
        Erstellt eine Zone aus einem Dictionary.
        
        Args:
            data: Dictionary mit Zonen-Daten
        
        Returns:
            Zone: Neue Zone-Instanz
        """
        return cls(
            id=data['id'],
            name=data['name'],
            x_min=data['x_min'],
            x_max=data['x_max'],
            y_min=data['y_min'],
            y_max=data['y_max'],
            enabled=data.get('enabled', True)
        )
    
    def __str__(self) -> str:
        """String-Repräsentation der Zone"""
        status = "✓" if self.enabled else "✗"
        return (f"Zone {self.id} '{self.name}' {status} "
                f"[X:{self.x_min}..{self.x_max}, Y:{self.y_min}..{self.y_max}]")


@dataclass
class ZoneOccupancy:
    """
    Repräsentiert den Belegungsstatus einer Zone.
    
    Verfolgt ob und wie viele Ziele sich in einer Zone befinden,
    sowie Timestamps für Status-Änderungen.
    
    Attributes:
        zone_id: ID der überwachten Zone
        occupied: Ob mindestens ein Ziel in der Zone ist
        target_count: Anzahl der Ziele in der Zone (0-3)
        target_ids: IDs der Ziele in der Zone (0-2)
        last_changed: Timestamp der letzten Statusänderung
        last_updated: Timestamp des letzten Updates
    """
    
    zone_id: int
    occupied: bool = False
    target_count: int = 0
    target_ids: List[int] = field(default_factory=list)
    last_changed: float = field(default_factory=time.time)
    last_updated: float = field(default_factory=time.time)
    
    def update(self, target_ids: List[int]) -> bool:
        """
        Aktualisiert den Occupancy-Status.
        
        Args:
            target_ids: Liste der IDs von Zielen in der Zone
        
        Returns:
            bool: True wenn sich der Status geändert hat
        """
        old_occupied = self.occupied
        self.target_ids = target_ids
        self.target_count = len(target_ids)
        self.occupied = self.target_count > 0
        self.last_updated = time.time()
        
        # Status hat sich geändert?
        if old_occupied != self.occupied:
            self.last_changed = self.last_updated
            return True
        
        return False
    
    def to_dict(self) -> dict:
        """
        Konvertiert den Status in ein Dictionary (für JSON/API).
        
        Returns:
            dict: Status als Dictionary
        """
        return {
            'zone_id': self.zone_id,
            'occupied': self.occupied,
            'target_count': self.target_count,
            'target_ids': self.target_ids,
            'last_changed': self.last_changed,
            'last_updated': self.last_updated
        }
    
    def __str__(self) -> str:
        """String-Repräsentation des Status"""
        status = "OCCUPIED" if self.occupied else "EMPTY"
        return f"ZoneOccupancy(zone={self.zone_id}, {status}, targets={self.target_ids})"


@dataclass
class MQTTConfig:
    """
    Konfiguration für MQTT Verbindung.
    
    Attributes:
        broker_host: MQTT Broker Hostname/IP
        broker_port: MQTT Broker Port
        username: Optional: MQTT Username
        password: Optional: MQTT Passwort
        client_id: Client ID für MQTT Verbindung
        base_topic: Basis-Topic für alle Nachrichten
        qos: Quality of Service Level (0, 1, 2)
        retain: Ob Nachrichten retained werden sollen
    """
    
    broker_host: str = "localhost"
    broker_port: int = 1883
    username: Optional[str] = None
    password: Optional[str] = None
    client_id: str = "hlk-ld2450"
    base_topic: str = "sensors/hlk-2450"
    qos: int = 0
    retain: bool = False
    
    def to_dict(self) -> dict:
        """Konvertiert Config in Dictionary"""
        return {
            'broker_host': self.broker_host,
            'broker_port': self.broker_port,
            'username': self.username,
            'password': self.password,
            'client_id': self.client_id,
            'base_topic': self.base_topic,
            'qos': self.qos,
            'retain': self.retain
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> 'MQTTConfig':
        """Erstellt Config aus Dictionary"""
        return cls(
            broker_host=data.get('broker_host', 'localhost'),
            broker_port=data.get('broker_port', 1883),
            username=data.get('username'),
            password=data.get('password'),
            client_id=data.get('client_id', 'hlk-ld2450'),
            base_topic=data.get('base_topic', 'sensors/hlk-2450'),
            qos=data.get('qos', 0),
            retain=data.get('retain', False)
        )
