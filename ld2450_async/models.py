"""
Datenmodelle für LD2450 Sensordaten

Dieses Modul enthält die Datenklassen zur Repräsentation
von erkannten Zielen und kompletten Sensor-Frames.
"""

import math
import time
from dataclasses import dataclass, field
from typing import List


@dataclass
class TargetData:
    """
    Datenklasse für ein einzelnes erkanntes Ziel.
    
    Der LD2450 Sensor kann bis zu 3 Ziele gleichzeitig erfassen.
    Jedes Ziel hat eine Position (X/Y), Geschwindigkeit und Auflösung.
    
    Koordinatensystem:
        - Ursprung (0,0) ist am Sensor
        - X-Achse: horizontal, positiv nach rechts
        - Y-Achse: Tiefe/Entfernung vom Sensor, positiv nach vorne
        - Alle Koordinaten in Millimetern (mm)
    
    Attributes:
        x: X-Koordinate in mm (horizontal, -links/+rechts)
        y: Y-Koordinate in mm (Tiefe, immer positiv)
        speed: Geschwindigkeit in cm/s 
               (positiv = sich entfernend, negativ = sich nähernd)
        distance_resolution: Entfernungsauflösung des Sensors
    
    Example:
        target = TargetData(x=500, y=2000, speed=-50, distance_resolution=0)
        print(f"Distanz: {target.distance:.0f}mm")  # ~2062mm
        print(f"Winkel: {target.angle:.1f}°")       # ~14.0°
    """
    
    x: int  # X-Koordinate in mm
    y: int  # Y-Koordinate in mm  
    speed: int  # Geschwindigkeit in cm/s
    distance_resolution: int  # Entfernungsauflösung
    
    @property
    def distance(self) -> float:
        """
        Berechnet die euklidische Distanz zum Ziel.
        
        Die Distanz wird aus den X- und Y-Koordinaten berechnet
        nach dem Satz des Pythagoras: d = √(x² + y²)
        
        Returns:
            float: Distanz zum Ziel in Millimetern (mm)
        
        Example:
            target = TargetData(x=300, y=400, speed=0, distance_resolution=0)
            print(target.distance)  # 500.0
        """
        return math.sqrt(self.x**2 + self.y**2)
    
    @property
    def angle(self) -> float:
        """
        Berechnet den Winkel zum Ziel relativ zur Sensorachse.
        
        Der Winkel wird als Azimut berechnet:
        - 0° bedeutet direkt vor dem Sensor (entlang Y-Achse)
        - Positive Werte: Ziel ist rechts vom Sensor
        - Negative Werte: Ziel ist links vom Sensor
        - Bereich: -90° bis +90°
        
        Returns:
            float: Winkel in Grad (degrees)
        
        Example:
            # Ziel direkt vor dem Sensor
            target1 = TargetData(x=0, y=1000, speed=0, distance_resolution=0)
            print(target1.angle)  # 0.0
            
            # Ziel 45° nach rechts
            target2 = TargetData(x=1000, y=1000, speed=0, distance_resolution=0)
            print(target2.angle)  # 45.0
        """
        if self.y == 0:
            # Sonderfall: Ziel auf gleicher Höhe wie Sensor
            return 90.0 if self.x > 0 else -90.0
        return math.degrees(math.atan2(self.x, self.y))
    
    @property
    def is_approaching(self) -> bool:
        """
        Prüft ob sich das Ziel auf den Sensor zubewegt.
        
        Returns:
            bool: True wenn Ziel sich nähert (negative Geschwindigkeit)
        """
        return self.speed < 0
    
    @property
    def is_valid(self) -> bool:
        """
        Prüft ob das Ziel gültige Koordinaten hat.
        
        Ein Ziel mit X=0 und Y=0 wird als ungültig/nicht erkannt betrachtet.
        
        Returns:
            bool: True wenn Ziel gültige Koordinaten hat
        """
        return self.x != 0 or self.y != 0
    
    def __str__(self) -> str:
        """
        Gibt eine lesbare String-Repräsentation des Ziels zurück.
        
        Returns:
            str: Formatierte Zielinformationen
        """
        direction = "→" if self.speed > 0 else "←" if self.speed < 0 else "○"
        return (f"Target(pos=({self.x}, {self.y})mm, "
                f"dist={self.distance:.0f}mm, "
                f"angle={self.angle:.1f}°, "
                f"speed={direction}{abs(self.speed)}cm/s)")


@dataclass
class SensorFrame:
    """
    Ein kompletter Frame mit allen vom Sensor erkannten Zielen.
    
    Der LD2450 sendet kontinuierlich Frames mit Zielinformationen.
    Jeder Frame kann bis zu 3 Ziele enthalten und hat einen Zeitstempel.
    
    Attributes:
        targets: Liste der erkannten Ziele (TargetData Objekte)
        timestamp: Unix-Zeitstempel wann der Frame empfangen wurde
    
    Example:
        frame = SensorFrame(
            targets=[
                TargetData(x=100, y=500, speed=-20, distance_resolution=0),
                TargetData(x=-200, y=800, speed=10, distance_resolution=0)
            ]
        )
        print(f"Erkannte Ziele: {frame.target_count}")
        print(f"Nächstes Ziel: {frame.nearest_target}")
    """
    
    targets: List[TargetData] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)
    
    @property
    def target_count(self) -> int:
        """
        Gibt die Anzahl der gültigen erkannten Ziele zurück.
        
        Ziele mit X=0 und Y=0 werden als ungültig betrachtet
        und nicht mitgezählt.
        
        Returns:
            int: Anzahl gültiger Ziele (0-3)
        """
        return len([t for t in self.targets if t.is_valid])
    
    @property
    def has_targets(self) -> bool:
        """
        Prüft ob mindestens ein gültiges Ziel erkannt wurde.
        
        Returns:
            bool: True wenn mindestens ein Ziel vorhanden
        """
        return self.target_count > 0
    
    @property
    def nearest_target(self) -> TargetData | None:
        """
        Gibt das nächstgelegene Ziel zurück.
        
        Findet das Ziel mit der geringsten Distanz zum Sensor.
        
        Returns:
            TargetData | None: Das nächste Ziel oder None wenn keine Ziele
        """
        valid_targets = [t for t in self.targets if t.is_valid]
        if not valid_targets:
            return None
        return min(valid_targets, key=lambda t: t.distance)
    
    @property
    def approaching_targets(self) -> List[TargetData]:
        """
        Gibt alle sich nähernden Ziele zurück.
        
        Returns:
            List[TargetData]: Liste der sich nähernden Ziele
        """
        return [t for t in self.targets if t.is_valid and t.is_approaching]
    
    def __str__(self) -> str:
        """
        Gibt eine lesbare String-Repräsentation des Frames zurück.
        
        Returns:
            str: Formatierte Frame-Informationen
        """
        return (f"SensorFrame(targets={self.target_count}, "
                f"timestamp={self.timestamp:.3f})")
