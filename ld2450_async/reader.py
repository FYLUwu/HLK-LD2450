"""
Asynchroner LD2450 Sensor Reader

Dieses Modul enthält die Hauptklasse für das nicht-blockierende
Auslesen des LD2450 Radar-Sensors mittels asyncio.
"""

import asyncio
import time
from collections import deque
from typing import Callable, Optional, List, Awaitable

from .models import TargetData, SensorFrame
from .constants import (
    REPORT_HEADER,
    REPORT_TAIL,
    FRAME_SIZE,
    DEFAULT_PORT,
    DEFAULT_BAUDRATE,
    DEFAULT_HISTORY_SIZE,
    READ_TIMEOUT,
    ASYNC_SERIAL_AVAILABLE,
)


class LD2450AsyncReader:
    """
    Asynchroner Reader für den LD2450 Radar-Sensor.
    
    Diese Klasse ermöglicht das nicht-blockierende, kontinuierliche Auslesen
    von Sensordaten. Andere asyncio-Tasks können parallel ausgeführt werden.
    
    Features:
        - Nicht-blockierendes Lesen via asyncio
        - Callback-System für Echtzeit-Benachrichtigungen
        - History-Buffer für die letzten N Frames
        - Statistiken über Verbindungsqualität
    
    Architektur:
        Die Klasse verwendet pyserial-asyncio für asynchrone serielle
        Kommunikation. Eingehende Daten werden gepuffert und zu Frames
        zusammengesetzt. Gültige Frames werden gespeichert und lösen
        registrierte Callbacks aus.
    
    Example:
        ```python
        reader = LD2450AsyncReader('/dev/ttyAMA0')
        
        def on_frame(frame: SensorFrame):
            print(f"Neue Daten: {frame.target_count} Ziele")
        
        reader.register_callback(on_frame)
        await reader.start()
        ```
    
    Attributes:
        port: Serieller Port für die Verbindung
        baudrate: Baudrate der seriellen Verbindung
    """
    
    def __init__(self, 
                 port: str = DEFAULT_PORT, 
                 baudrate: int = DEFAULT_BAUDRATE,
                 history_size: int = DEFAULT_HISTORY_SIZE):
        """
        Initialisiert den AsyncReader.
        
        Erstellt eine neue Reader-Instanz mit den angegebenen Verbindungs-
        parametern. Die Verbindung wird erst beim Aufruf von start() 
        hergestellt.
        
        Args:
            port: Serieller Port für die Verbindung.
                  Linux: '/dev/ttyAMA0', '/dev/ttyUSB0'
                  Windows: 'COM3', 'COM4', etc.
            baudrate: Baudrate für die serielle Kommunikation.
                      Standard ist 256000 (LD2450 Default).
                      Unterstützt: 9600, 19200, 38400, 57600, 
                                   115200, 230400, 256000, 460800
            history_size: Maximale Anzahl der im History-Buffer 
                          gespeicherten Frames. Ältere Frames werden
                          automatisch verworfen.
        
        Example:
            # Standard-Konfiguration
            reader = LD2450AsyncReader()
            
            # Raspberry Pi mit USB-Adapter
            reader = LD2450AsyncReader('/dev/ttyUSB0', 256000)
            
            # Windows
            reader = LD2450AsyncReader('COM3', 256000)
        """
        self.port = port
        self.baudrate = baudrate
        self._history_size = history_size
        
        # Interne Zustände
        self._running = False
        self._latest_frame: Optional[SensorFrame] = None
        self._history: deque[SensorFrame] = deque(maxlen=history_size)
        self._callbacks: List[Callable[[SensorFrame], None]] = []
        self._async_callbacks: List[Callable[[SensorFrame], Awaitable[None]]] = []
        
        # Statistiken
        self._frames_received = 0
        self._frames_corrupted = 0
        self._start_time: Optional[float] = None
    
    # =========================================================================
    # PROPERTIES - Zugriff auf aktuelle Daten und Status
    # =========================================================================
    
    @property
    def latest_frame(self) -> Optional[SensorFrame]:
        """
        Gibt den zuletzt empfangenen Frame zurück.
        
        Ermöglicht direkten Zugriff auf die aktuellsten Sensordaten
        ohne Callback-Registrierung.
        
        Returns:
            SensorFrame | None: Der letzte Frame oder None wenn noch
                                keine Daten empfangen wurden.
        
        Example:
            frame = reader.latest_frame
            if frame and frame.has_targets:
                print(f"Nächstes Ziel: {frame.nearest_target.distance}mm")
        """
        return self._latest_frame
    
    @property
    def latest_targets(self) -> List[TargetData]:
        """
        Gibt die Ziele des letzten Frames zurück.
        
        Praktische Kurzform für den Zugriff auf die Zielliste
        ohne den gesamten Frame abzufragen.
        
        Returns:
            List[TargetData]: Liste der Ziele (kann leer sein)
        
        Example:
            for target in reader.latest_targets:
                print(f"Ziel bei {target.x}, {target.y}")
        """
        if self._latest_frame:
            return self._latest_frame.targets
        return []
    
    @property
    def is_running(self) -> bool:
        """
        Gibt zurück ob der Reader aktiv läuft.
        
        Returns:
            bool: True wenn der Reader gestartet und aktiv ist
        """
        return self._running
    
    @property
    def statistics(self) -> dict:
        """
        Gibt Statistiken über die Verbindungsqualität zurück.
        
        Nützlich für Debugging und Monitoring der Sensorverbindung.
        
        Returns:
            dict: Dictionary mit folgenden Schlüsseln:
                - frames_received: Anzahl erfolgreich empfangener Frames
                - frames_corrupted: Anzahl fehlerhafter/verworfener Frames
                - runtime_seconds: Laufzeit seit start() in Sekunden
                - frames_per_second: Durchschnittliche Frame-Rate
                - corruption_rate: Anteil fehlerhafter Frames (0.0-1.0)
        
        Example:
            stats = reader.statistics
            print(f"FPS: {stats['frames_per_second']:.1f}")
            print(f"Fehlerrate: {stats['corruption_rate']*100:.1f}%")
        """
        runtime = time.time() - self._start_time if self._start_time else 0
        total_frames = self._frames_received + self._frames_corrupted
        
        return {
            'frames_received': self._frames_received,
            'frames_corrupted': self._frames_corrupted,
            'runtime_seconds': runtime,
            'frames_per_second': self._frames_received / runtime if runtime > 0 else 0,
            'corruption_rate': self._frames_corrupted / total_frames if total_frames > 0 else 0
        }
    
    # =========================================================================
    # HISTORY - Zugriff auf vergangene Frames
    # =========================================================================
    
    def get_history(self, count: Optional[int] = None) -> List[SensorFrame]:
        """
        Gibt die letzten N Frames aus dem History-Buffer zurück.
        
        Der History-Buffer speichert automatisch die letzten Frames
        (Größe definiert durch history_size im Konstruktor).
        
        Args:
            count: Anzahl der zurückzugebenden Frames.
                   None = alle verfügbaren Frames im Buffer.
        
        Returns:
            List[SensorFrame]: Liste der Frames, chronologisch geordnet
                               (ältester zuerst, neuester zuletzt)
        
        Example:
            # Letzte 10 Frames abrufen
            recent = reader.get_history(10)
            
            # Durchschnittliche Zielanzahl berechnen
            avg_targets = sum(f.target_count for f in recent) / len(recent)
        """
        history_list = list(self._history)
        if count is not None:
            return history_list[-count:]
        return history_list
    
    def clear_history(self):
        """
        Leert den History-Buffer.
        
        Entfernt alle gespeicherten Frames aus dem Buffer.
        Nützlich wenn man mit frischen Daten starten möchte.
        """
        self._history.clear()
    
    # =========================================================================
    # CALLBACKS - Registrierung von Benachrichtigungen
    # =========================================================================
    
    def register_callback(self, callback: Callable[[SensorFrame], None]):
        """
        Registriert einen synchronen Callback für neue Frames.
        
        Der Callback wird bei jedem empfangenen Frame aufgerufen.
        
        WICHTIG: Der Callback sollte schnell ausführen (< 10ms),
        da er den Reader-Loop blockiert. Für aufwändige Operationen
        sollte register_async_callback() verwendet werden.
        
        Args:
            callback: Funktion die einen SensorFrame als Parameter nimmt.
                      Signatur: (frame: SensorFrame) -> None
        
        Example:
            def on_frame(frame: SensorFrame):
                if frame.has_targets:
                    print(f"Ziel erkannt bei {frame.nearest_target.distance}mm")
            
            reader.register_callback(on_frame)
        """
        self._callbacks.append(callback)
    
    def register_async_callback(self, callback: Callable[[SensorFrame], Awaitable[None]]):
        """
        Registriert einen asynchronen Callback für neue Frames.
        
        Async Callbacks eignen sich für aufwändige Operationen wie:
        - Datenbank-Schreiboperationen
        - Netzwerk-Kommunikation
        - Datei-I/O
        
        Args:
            callback: Async-Funktion die einen SensorFrame als Parameter nimmt.
                      Signatur: async (frame: SensorFrame) -> None
        
        Example:
            async def on_frame_async(frame: SensorFrame):
                await database.insert(frame)
                await websocket.send(frame.to_json())
            
            reader.register_async_callback(on_frame_async)
        """
        self._async_callbacks.append(callback)
    
    def unregister_callback(self, callback: Callable):
        """
        Entfernt einen zuvor registrierten Callback.
        
        Funktioniert sowohl für synchrone als auch asynchrone Callbacks.
        
        Args:
            callback: Der zu entfernende Callback
        
        Example:
            reader.unregister_callback(my_callback_function)
        """
        if callback in self._callbacks:
            self._callbacks.remove(callback)
        if callback in self._async_callbacks:
            self._async_callbacks.remove(callback)
    
    # =========================================================================
    # PARSING - Interne Methoden zur Datenverarbeitung
    # =========================================================================
    
    def _parse_target(self, target_bytes: bytes) -> TargetData:
        """
        Parst die Rohdaten eines einzelnen Ziels.
        
        Konvertiert 8 Bytes Rohdaten in ein TargetData-Objekt.
        Wendet die nötige Vorzeichenkorrektur an (LD2450 Protokoll).
        
        Args:
            target_bytes: 8 Bytes Rohdaten für ein Ziel
                          [X_low, X_high, Y_low, Y_high, 
                           Speed_low, Speed_high, Res_low, Res_high]
        
        Returns:
            TargetData: Geparstes Zielobjekt
        """
        # Little-Endian Integer parsen
        x = int.from_bytes(target_bytes[0:2], byteorder='little', signed=True)
        y = int.from_bytes(target_bytes[2:4], byteorder='little', signed=True)
        speed = int.from_bytes(target_bytes[4:6], byteorder='little', signed=True)
        distance_resolution = int.from_bytes(target_bytes[6:8], byteorder='little', signed=False)
        
        # Vorzeichenkorrektur nach LD2450 Protokoll-Spezifikation
        # Negative Werte werden mit Offset 2^15 kodiert
        x = x if x >= 0 else -2**15 - x
        y = y if y >= 0 else -2**15 - y
        speed = speed if speed >= 0 else -2**15 - speed
        
        return TargetData(x=x, y=y, speed=speed, distance_resolution=distance_resolution)
    
    def _parse_frame(self, frame_bytes: bytes) -> Optional[SensorFrame]:
        """
        Parst einen kompletten Frame mit Header, Daten und Tail.
        
        Validiert die Frame-Struktur und extrahiert alle Ziele.
        
        Args:
            frame_bytes: 30 Bytes eines kompletten Frames
        
        Returns:
            SensorFrame | None: Geparstes Frame-Objekt oder None bei Fehler
        """
        # Frame-Struktur validieren
        if len(frame_bytes) != FRAME_SIZE:
            return None
        
        if not frame_bytes.startswith(REPORT_HEADER):
            return None
        
        if not frame_bytes.endswith(REPORT_TAIL):
            return None
        
        # Alle drei möglichen Ziele parsen
        targets = []
        for i in range(3):
            offset = 4 + i * 8  # Header ist 4 Bytes, jedes Ziel 8 Bytes
            target_bytes = frame_bytes[offset:offset + 8]
            target = self._parse_target(target_bytes)
            
            # Nur gültige Ziele (nicht 0,0) zur Liste hinzufügen
            if target.is_valid:
                targets.append(target)
        
        return SensorFrame(targets=targets, timestamp=time.time())
    
    async def _notify_callbacks(self, frame: SensorFrame):
        """
        Benachrichtigt alle registrierten Callbacks über einen neuen Frame.
        
        Ruft zuerst alle synchronen, dann alle asynchronen Callbacks auf.
        Fängt Exceptions ab um den Reader-Loop nicht zu unterbrechen.
        
        Args:
            frame: Der neue SensorFrame
        """
        # Synchrone Callbacks ausführen
        for callback in self._callbacks:
            try:
                callback(frame)
            except Exception as e:
                print(f"⚠️  Fehler im Callback: {e}")
        
        # Asynchrone Callbacks ausführen
        for async_callback in self._async_callbacks:
            try:
                await async_callback(frame)
            except Exception as e:
                print(f"⚠️  Fehler im async Callback: {e}")
    
    # =========================================================================
    # MAIN LOOP - Starten und Stoppen des Readers
    # =========================================================================
    
    async def start(self):
        """
        Startet den asynchronen Reader und beginnt mit dem Lesen von Daten.
        
        Diese Methode ist ein Coroutine der kontinuierlich läuft bis stop()
        aufgerufen wird oder ein Fehler auftritt.
        
        WICHTIG: Diese Methode blockiert den aktuellen Task. Verwenden Sie
        asyncio.create_task() oder asyncio.gather() um parallel andere
        Tasks auszuführen.
        
        Raises:
            ImportError: Wenn pyserial-asyncio nicht installiert ist
            Exception: Bei Verbindungsfehlern oder anderen I/O-Problemen
        
        Example:
            # Option 1: Als einziger Task
            await reader.start()
            
            # Option 2: Parallel mit anderen Tasks
            await asyncio.gather(
                reader.start(),
                other_async_function()
            )
            
            # Option 3: Als Background-Task
            task = asyncio.create_task(reader.start())
            # ... andere Operationen ...
            reader.stop()
            await task
        """
        if not ASYNC_SERIAL_AVAILABLE:
            raise ImportError(
                "pyserial-asyncio ist nicht installiert.\n"
                "Installieren mit: pip install pyserial-asyncio"
            )
        
        self._running = True
        self._start_time = time.time()
        
        print(f"🔌 Verbinde mit {self.port} @ {self.baudrate} baud...")
        
        try:
            # Asynchrone serielle Verbindung herstellen
            import serial_asyncio
            reader, writer = await serial_asyncio.open_serial_connection(
                url=self.port,
                baudrate=self.baudrate
            )
            
            print("✅ Verbindung hergestellt. Lese Daten...")
            
            # Empfangspuffer für eingehende Bytes
            buffer = bytearray()
            
            while self._running:
                # Daten lesen (nicht-blockierend durch asyncio)
                try:
                    data = await asyncio.wait_for(
                        reader.read(100), 
                        timeout=READ_TIMEOUT
                    )
                except asyncio.TimeoutError:
                    # Timeout ist normal, einfach weiter warten
                    continue
                
                if not data:
                    continue
                
                # Neue Daten zum Buffer hinzufügen
                buffer.extend(data)
                
                # Frames aus dem Buffer extrahieren
                while len(buffer) >= FRAME_SIZE:
                    # Frame-Header im Buffer suchen
                    header_pos = buffer.find(REPORT_HEADER)
                    
                    if header_pos == -1:
                        # Kein gültiger Header gefunden, Buffer verwerfen
                        buffer.clear()
                        break
                    
                    if header_pos > 0:
                        # Ungültige Daten vor dem Header entfernen
                        buffer = buffer[header_pos:]
                    
                    if len(buffer) < FRAME_SIZE:
                        # Noch nicht genug Daten für kompletten Frame
                        break
                    
                    # Frame extrahieren und parsen
                    frame_bytes = bytes(buffer[:FRAME_SIZE])
                    frame = self._parse_frame(frame_bytes)
                    
                    if frame:
                        # Gültiger Frame empfangen
                        self._frames_received += 1
                        self._latest_frame = frame
                        self._history.append(frame)
                        
                        # Callbacks benachrichtigen (als separater Task)
                        asyncio.create_task(self._notify_callbacks(frame))
                    else:
                        # Ungültiger/korrupter Frame
                        self._frames_corrupted += 1
                    
                    # Verarbeitete Bytes aus Buffer entfernen
                    buffer = buffer[FRAME_SIZE:]
            
            # Verbindung sauber schließen
            writer.close()
            await writer.wait_closed()
            
        except Exception as e:
            print(f"❌ Fehler beim Lesen: {e}")
            raise
        finally:
            self._running = False
            print("🛑 Reader gestoppt.")
    
    def stop(self):
        """
        Stoppt den Reader.
        
        Setzt das Running-Flag auf False, wodurch der Reader-Loop
        beim nächsten Durchlauf beendet wird.
        
        Die start()-Methode wird nach dem Stoppen sauber zurückkehren.
        
        Example:
            # Reader im Hintergrund starten
            task = asyncio.create_task(reader.start())
            
            # Nach 10 Sekunden stoppen
            await asyncio.sleep(10)
            reader.stop()
            
            # Auf sauberes Beenden warten
            await task
        """
        self._running = False
        print("⏹️  Reader wird gestoppt...")
    
    def reset_statistics(self):
        """
        Setzt die Statistik-Zähler zurück.
        
        Nützlich wenn man Statistiken für einen bestimmten Zeitraum
        erfassen möchte.
        """
        self._frames_received = 0
        self._frames_corrupted = 0
        self._start_time = time.time()
