"""
LD2450 Async Sensor Reader Package

Dieses Paket bietet eine nicht-blockierende, asynchrone Schnittstelle
zum HLK-LD2450 Radar-Sensor für die Zielerfassung.

Module:
    - models: Datenklassen für Ziele und Frames
    - reader: Asynchroner Reader für kontinuierliches Auslesen
    - provider: Singleton Data Provider für einfachen Zugriff
    - constants: Protokoll-Konstanten

Beispiel:
    from ld2450_async import LD2450AsyncReader, TargetData, SensorFrame
    
    reader = LD2450AsyncReader('/dev/ttyAMA0')
    await reader.start()
"""

from .models import TargetData, SensorFrame
from .reader import LD2450AsyncReader
from .provider import LD2450DataProvider
from .constants import (
    REPORT_HEADER, 
    REPORT_TAIL, 
    FRAME_SIZE,
    DEFAULT_PORT,
    DEFAULT_BAUDRATE,
    ASYNC_SERIAL_AVAILABLE
)

__version__ = "1.0.0"
__author__ = "LD2450 Project"

__all__ = [
    # Klassen
    "TargetData",
    "SensorFrame", 
    "LD2450AsyncReader",
    "LD2450DataProvider",
    # Konstanten
    "REPORT_HEADER",
    "REPORT_TAIL",
    "FRAME_SIZE",
    "DEFAULT_PORT",
    "DEFAULT_BAUDRATE",
    "ASYNC_SERIAL_AVAILABLE",
]
