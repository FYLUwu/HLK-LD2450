"""
Asynchroner LD2450 Sensor Reader

Diese Klasse ermöglicht nicht-blockierendes Auslesen des LD2450 Sensors
und stellt die Daten anderen Modulen über Callbacks oder direkten Zugriff bereit.
"""

import asyncio
from dataclasses import dataclass, field
from typing import Callable, Optional, List
from collections import deque
import time

# Versuche serial_asyncio zu importieren, falls nicht verfügbar -> Fallback Info
try:
    import serial_asyncio
    ASYNC_SERIAL_AVAILABLE = True
except ImportError:
    ASYNC_SERIAL_AVAILABLE = False
    print("Hinweis: 'pyserial-asyncio' nicht installiert. Installieren mit: pip install pyserial-asyncio")

# Importiere Konstanten aus dem bestehenden Protokoll
from serial_protocol import REPORT_HEADER, REPORT_TAIL


@dataclass
class TargetData:
    """Datenklasse für ein erkanntes Ziel"""
    x: int  # X-Koordinate in mm
    y: int  # Y-Koordinate in mm
    speed: int  # Geschwindigkeit in cm/s (positiv = sich entfernend, negativ = sich nähernd)
    distance_resolution: int  # Entfernungsauflösung
    
    @property
    def distance(self) -> float:
        """Berechnet die Distanz zum Ziel in mm"""
        return (self.x**2 + self.y**2)**0.5
    
    @property
    def angle(self) -> float:
        """Berechnet den Winkel zum Ziel in Grad"""
        import math
        if self.y == 0:
            return 90.0 if self.x > 0 else -90.0
        return math.degrees(math.atan2(self.x, self.y))


@dataclass
class SensorFrame:
    """Ein kompletter Frame mit allen erkannten Zielen"""
    targets: List[TargetData] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)
    
    @property
    def target_count(self) -> int:
        """Anzahl der erkannten Ziele (ohne Null-Ziele)"""
        return len([t for t in self.targets if t.x != 0 or t.y != 0])


class LD2450AsyncReader:
    """
    Asynchroner Reader für den LD2450 Radar-Sensor.
    
    Verwendung:
        reader = LD2450AsyncReader('/dev/ttyAMA0')
        reader.register_callback(my_callback_function)
        await reader.start()
    
    Oder mit direktem Datenzugriff:
        data = reader.latest_frame
        history = reader.get_history(count=10)
    """
    
    FRAME_SIZE = 30  # Bytes pro Frame
    
    def __init__(self, 
                 port: str = '/dev/ttyAMA0', 
                 baudrate: int = 256000,
                 history_size: int = 100):
        """
        Initialisiert den AsyncReader.
        
        Args:
            port: Serieller Port (z.B. '/dev/ttyAMA0' oder 'COM3')
            baudrate: Baudrate (Standard: 256000)
            history_size: Anzahl der gespeicherten Frames in der History
        """
        self.port = port
        self.baudrate = baudrate
        self._history_size = history_size
        
        # Interne Zustände
        self._running = False
        self._latest_frame: Optional[SensorFrame] = None
        self._history: deque[SensorFrame] = deque(maxlen=history_size)
        self._callbacks: List[Callable[[SensorFrame], None]] = []
        self._async_callbacks: List[Callable[[SensorFrame], asyncio.Future]] = []
        
        # Statistiken
        self._frames_received = 0
        self._frames_corrupted = 0
        self._start_time: Optional[float] = None
        
        # Transport/Protocol Referenzen
        self._transport = None
        self._protocol = None
    
    @property
    def latest_frame(self) -> Optional[SensorFrame]:
        """Gibt den zuletzt empfangenen Frame zurück"""
        return self._latest_frame
    
    @property
    def latest_targets(self) -> List[TargetData]:
        """Gibt die Ziele des letzten Frames zurück"""
        if self._latest_frame:
            return self._latest_frame.targets
        return []
    
    @property
    def is_running(self) -> bool:
        """Gibt zurück ob der Reader läuft"""
        return self._running
    
    @property
    def statistics(self) -> dict:
        """Gibt Statistiken über die Verbindung zurück"""
        runtime = time.time() - self._start_time if self._start_time else 0
        return {
            'frames_received': self._frames_received,
            'frames_corrupted': self._frames_corrupted,
            'runtime_seconds': runtime,
            'frames_per_second': self._frames_received / runtime if runtime > 0 else 0,
            'corruption_rate': self._frames_corrupted / (self._frames_received + self._frames_corrupted) 
                              if (self._frames_received + self._frames_corrupted) > 0 else 0
        }
    
    def get_history(self, count: Optional[int] = None) -> List[SensorFrame]:
        """
        Gibt die letzten N Frames zurück.
        
        Args:
            count: Anzahl der Frames (None = alle verfügbaren)
        
        Returns:
            Liste der Frames (neuester zuerst)
        """
        history_list = list(self._history)
        if count is not None:
            return history_list[-count:]
        return history_list
    
    def register_callback(self, callback: Callable[[SensorFrame], None]):
        """
        Registriert einen synchronen Callback für neue Frames.
        
        Der Callback wird bei jedem neuen Frame aufgerufen.
        ACHTUNG: Callback sollte schnell ausführen um den Reader nicht zu blockieren!
        
        Args:
            callback: Funktion die einen SensorFrame als Parameter nimmt
        """
        self._callbacks.append(callback)
    
    def register_async_callback(self, callback: Callable[[SensorFrame], asyncio.Future]):
        """
        Registriert einen asynchronen Callback für neue Frames.
        
        Args:
            callback: Async-Funktion die einen SensorFrame als Parameter nimmt
        """
        self._async_callbacks.append(callback)
    
    def unregister_callback(self, callback: Callable):
        """Entfernt einen registrierten Callback"""
        if callback in self._callbacks:
            self._callbacks.remove(callback)
        if callback in self._async_callbacks:
            self._async_callbacks.remove(callback)
    
    def _parse_target(self, target_bytes: bytes) -> TargetData:
        """Parst die Bytes eines einzelnen Ziels"""
        x = int.from_bytes(target_bytes[0:2], byteorder='little', signed=True)
        y = int.from_bytes(target_bytes[2:4], byteorder='little', signed=True)
        speed = int.from_bytes(target_bytes[4:6], byteorder='little', signed=True)
        distance_resolution = int.from_bytes(target_bytes[6:8], byteorder='little', signed=False)
        
        # Korrektur für negative Werte (wie im Original-Protokoll)
        x = x if x >= 0 else -2**15 - x
        y = y if y >= 0 else -2**15 - y
        speed = speed if speed >= 0 else -2**15 - speed
        
        return TargetData(x=x, y=y, speed=speed, distance_resolution=distance_resolution)
    
    def _parse_frame(self, frame_bytes: bytes) -> Optional[SensorFrame]:
        """Parst einen kompletten Frame"""
        # Validierung
        if len(frame_bytes) != self.FRAME_SIZE:
            return None
        
        if not frame_bytes.startswith(REPORT_HEADER):
            return None
        
        if not frame_bytes.endswith(REPORT_TAIL):
            return None
        
        # Parse alle drei Ziele
        targets = []
        for i in range(3):
            offset = 4 + i * 8
            target_bytes = frame_bytes[offset:offset + 8]
            target = self._parse_target(target_bytes)
            # Nur nicht-null Ziele hinzufügen
            if target.x != 0 or target.y != 0:
                targets.append(target)
        
        return SensorFrame(targets=targets, timestamp=time.time())
    
    async def _notify_callbacks(self, frame: SensorFrame):
        """Benachrichtigt alle registrierten Callbacks"""
        # Synchrone Callbacks
        for callback in self._callbacks:
            try:
                callback(frame)
            except Exception as e:
                print(f"Fehler im Callback: {e}")
        
        # Asynchrone Callbacks
        for async_callback in self._async_callbacks:
            try:
                await async_callback(frame)
            except Exception as e:
                print(f"Fehler im async Callback: {e}")
    
    async def start(self):
        """
        Startet den asynchronen Reader.
        
        Diese Methode blockiert und liest kontinuierlich Daten.
        Verwenden Sie asyncio.create_task() um parallel andere Tasks auszuführen.
        """
        if not ASYNC_SERIAL_AVAILABLE:
            raise ImportError("pyserial-asyncio ist nicht installiert. "
                            "Installieren mit: pip install pyserial-asyncio")
        
        self._running = True
        self._start_time = time.time()
        
        print(f"Verbinde mit {self.port} @ {self.baudrate} baud...")
        
        try:
            reader, writer = await serial_asyncio.open_serial_connection(
                url=self.port,
                baudrate=self.baudrate
            )
            
            print("Verbindung hergestellt. Lese Daten...")
            
            buffer = bytearray()
            
            while self._running:
                # Daten lesen (nicht-blockierend durch asyncio)
                try:
                    data = await asyncio.wait_for(reader.read(100), timeout=1.0)
                except asyncio.TimeoutError:
                    continue
                
                if not data:
                    continue
                
                buffer.extend(data)
                
                # Frames aus dem Buffer extrahieren
                while len(buffer) >= self.FRAME_SIZE:
                    # Header suchen
                    header_pos = buffer.find(REPORT_HEADER)
                    
                    if header_pos == -1:
                        # Kein Header gefunden, Buffer leeren
                        buffer.clear()
                        break
                    
                    if header_pos > 0:
                        # Daten vor dem Header verwerfen
                        buffer = buffer[header_pos:]
                    
                    if len(buffer) < self.FRAME_SIZE:
                        break
                    
                    # Frame extrahieren und parsen
                    frame_bytes = bytes(buffer[:self.FRAME_SIZE])
                    frame = self._parse_frame(frame_bytes)
                    
                    if frame:
                        self._frames_received += 1
                        self._latest_frame = frame
                        self._history.append(frame)
                        
                        # Callbacks benachrichtigen (nicht-blockierend)
                        asyncio.create_task(self._notify_callbacks(frame))
                    else:
                        self._frames_corrupted += 1
                    
                    # Frame aus Buffer entfernen
                    buffer = buffer[self.FRAME_SIZE:]
            
            writer.close()
            await writer.wait_closed()
            
        except Exception as e:
            print(f"Fehler beim Lesen: {e}")
            raise
        finally:
            self._running = False
    
    def stop(self):
        """Stoppt den Reader"""
        self._running = False
        print("Reader wird gestoppt...")


class LD2450DataProvider:
    """
    Singleton-artiger Data Provider für einfachen Zugriff aus anderen Modulen.
    
    Verwendung:
        # Initialisierung (einmalig)
        provider = LD2450DataProvider.get_instance()
        await provider.start('/dev/ttyAMA0')
        
        # Zugriff aus anderen Modulen
        provider = LD2450DataProvider.get_instance()
        targets = provider.get_targets()
    """
    
    _instance: Optional['LD2450DataProvider'] = None
    
    def __init__(self):
        self._reader: Optional[LD2450AsyncReader] = None
    
    @classmethod
    def get_instance(cls) -> 'LD2450DataProvider':
        """Gibt die Singleton-Instanz zurück"""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance
    
    async def start(self, port: str = '/dev/ttyAMA0', baudrate: int = 256000):
        """Startet den internen Reader"""
        self._reader = LD2450AsyncReader(port, baudrate)
        await self._reader.start()
    
    def start_background(self, port: str = '/dev/ttyAMA0', baudrate: int = 256000) -> asyncio.Task:
        """Startet den Reader als Background-Task und gibt den Task zurück"""
        self._reader = LD2450AsyncReader(port, baudrate)
        return asyncio.create_task(self._reader.start())
    
    def get_targets(self) -> List[TargetData]:
        """Gibt die aktuellen Ziele zurück"""
        if self._reader:
            return self._reader.latest_targets
        return []
    
    def get_frame(self) -> Optional[SensorFrame]:
        """Gibt den aktuellen Frame zurück"""
        if self._reader:
            return self._reader.latest_frame
        return None
    
    def register_callback(self, callback: Callable[[SensorFrame], None]):
        """Registriert einen Callback"""
        if self._reader:
            self._reader.register_callback(callback)
    
    def stop(self):
        """Stoppt den Reader"""
        if self._reader:
            self._reader.stop()


# Beispiel-Verwendung
async def example_usage():
    """Beispiel für die Verwendung des AsyncReaders"""
    
    # Callback-Funktion
    def on_new_frame(frame: SensorFrame):
        if frame.targets:
            print(f"[{frame.timestamp:.2f}] {len(frame.targets)} Ziel(e) erkannt:")
            for i, target in enumerate(frame.targets):
                print(f"  Ziel {i+1}: X={target.x}mm, Y={target.y}mm, "
                      f"Distanz={target.distance:.0f}mm, Winkel={target.angle:.1f}°, "
                      f"Speed={target.speed}cm/s")
    
    # Async Callback-Funktion
    async def on_new_frame_async(frame: SensorFrame):
        # Hier können async Operationen durchgeführt werden
        # z.B. Daten in eine Datenbank schreiben
        await asyncio.sleep(0)  # Platzhalter
    
    # Reader erstellen und Callbacks registrieren
    reader = LD2450AsyncReader(port='/dev/ttyAMA0', baudrate=256000)
    reader.register_callback(on_new_frame)
    reader.register_async_callback(on_new_frame_async)
    
    # Anderer paralleler Task
    async def other_module():
        while True:
            print(f"[Other Module] Aktuell {len(reader.latest_targets)} Ziele")
            stats = reader.statistics
            print(f"[Other Module] FPS: {stats['frames_per_second']:.1f}")
            await asyncio.sleep(2)
    
    # Beide Tasks parallel ausführen
    try:
        await asyncio.gather(
            reader.start(),
            other_module()
        )
    except KeyboardInterrupt:
        reader.stop()


if __name__ == "__main__":
    print("LD2450 Async Reader Test")
    print("=" * 40)
    asyncio.run(example_usage())
