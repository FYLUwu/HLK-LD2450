"""
LD2450 Data Provider - Singleton für globalen Datenzugriff

Dieses Modul stellt einen Singleton Data Provider bereit, der den
einfachen Zugriff auf Sensordaten aus verschiedenen Modulen ermöglicht,
ohne dass eine Reader-Instanz weitergegeben werden muss.
"""

import asyncio
from typing import Callable, Optional, List

from .models import TargetData, SensorFrame
from .reader import LD2450AsyncReader
from .constants import DEFAULT_PORT, DEFAULT_BAUDRATE


class LD2450DataProvider:
    """
    Singleton Data Provider für globalen Zugriff auf LD2450 Sensordaten.
    
    Diese Klasse implementiert das Singleton-Pattern und ermöglicht es,
    von überall im Programm auf die aktuellen Sensordaten zuzugreifen,
    ohne eine Reader-Instanz explizit weitergeben zu müssen.
    
    Anwendungsfälle:
        - Web-Server der Sensordaten bereitstellt
        - Mehrere Module die auf dieselben Daten zugreifen
        - Einfache Integration in bestehende Projekte
    
    Architektur:
        Der Provider kapselt einen LD2450AsyncReader und stellt eine
        vereinfachte API bereit. Es existiert nur eine Instanz im
        gesamten Programm (Singleton).
    
    Example:
        ```python
        # In der Haupt-Datei
        provider = LD2450DataProvider.get_instance()
        task = provider.start_background('/dev/ttyAMA0')
        
        # In einem anderen Modul
        provider = LD2450DataProvider.get_instance()
        targets = provider.get_targets()
        
        # In einem Web-Handler
        @app.route('/api/targets')
        def get_targets():
            provider = LD2450DataProvider.get_instance()
            return jsonify(provider.get_targets())
        ```
    
    Attributes:
        _instance: Die Singleton-Instanz (Klassenvariable)
    """
    
    # Singleton-Instanz
    _instance: Optional['LD2450DataProvider'] = None
    
    def __init__(self):
        """
        Initialisiert den Data Provider.
        
        HINWEIS: Verwenden Sie get_instance() statt direkter Instanzierung,
        um das Singleton-Pattern zu nutzen.
        """
        self._reader: Optional[LD2450AsyncReader] = None
        self._background_task: Optional[asyncio.Task] = None
    
    @classmethod
    def get_instance(cls) -> 'LD2450DataProvider':
        """
        Gibt die Singleton-Instanz des Data Providers zurück.
        
        Erstellt eine neue Instanz beim ersten Aufruf, gibt danach
        immer dieselbe Instanz zurück.
        
        Returns:
            LD2450DataProvider: Die globale Singleton-Instanz
        
        Example:
            # Erster Aufruf erstellt Instanz
            provider1 = LD2450DataProvider.get_instance()
            
            # Zweiter Aufruf gibt dieselbe Instanz zurück
            provider2 = LD2450DataProvider.get_instance()
            
            assert provider1 is provider2  # True
        """
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance
    
    @classmethod
    def reset_instance(cls):
        """
        Setzt die Singleton-Instanz zurück (für Tests).
        
        WARNUNG: Nur für Tests verwenden! Im normalen Betrieb sollte
        die Instanz nicht zurückgesetzt werden.
        """
        if cls._instance and cls._instance._reader:
            cls._instance._reader.stop()
        cls._instance = None
    
    # =========================================================================
    # READER LIFECYCLE - Starten und Stoppen
    # =========================================================================
    
    async def start(self, port: str = DEFAULT_PORT, baudrate: int = DEFAULT_BAUDRATE):
        """
        Startet den internen Reader (blockierend).
        
        Diese Methode blockiert bis stop() aufgerufen wird.
        Für nicht-blockierendes Starten siehe start_background().
        
        Args:
            port: Serieller Port für die Verbindung
            baudrate: Baudrate für die serielle Kommunikation
        
        Example:
            provider = LD2450DataProvider.get_instance()
            await provider.start('/dev/ttyAMA0')  # Blockiert
        """
        self._reader = LD2450AsyncReader(port, baudrate)
        await self._reader.start()
    
    def start_background(self, 
                         port: str = DEFAULT_PORT, 
                         baudrate: int = DEFAULT_BAUDRATE,
                         history_size: int = 100) -> asyncio.Task:
        """
        Startet den Reader als Hintergrund-Task (nicht-blockierend).
        
        Der Reader läuft als separater asyncio-Task und blockiert nicht
        den aufrufenden Code. Der zurückgegebene Task kann verwendet
        werden um auf das Ende zu warten oder den Status zu prüfen.
        
        Args:
            port: Serieller Port für die Verbindung
            baudrate: Baudrate für die serielle Kommunikation
            history_size: Größe des History-Buffers
        
        Returns:
            asyncio.Task: Der Hintergrund-Task des Readers
        
        Example:
            provider = LD2450DataProvider.get_instance()
            task = provider.start_background('/dev/ttyAMA0')
            
            # Code läuft weiter während Reader im Hintergrund läuft
            await asyncio.sleep(1)
            targets = provider.get_targets()
            
            # Später: Reader stoppen
            provider.stop()
            await task  # Auf sauberes Beenden warten
        """
        self._reader = LD2450AsyncReader(port, baudrate, history_size)
        self._background_task = asyncio.create_task(self._reader.start())
        return self._background_task
    
    def stop(self):
        """
        Stoppt den Reader.
        
        Beendet die serielle Verbindung und den Reader-Loop.
        Nach dem Stoppen können keine Daten mehr empfangen werden.
        
        Example:
            provider = LD2450DataProvider.get_instance()
            provider.stop()
        """
        if self._reader:
            self._reader.stop()
    
    @property
    def is_running(self) -> bool:
        """
        Prüft ob der Reader aktiv läuft.
        
        Returns:
            bool: True wenn der Reader gestartet und aktiv ist
        """
        return self._reader is not None and self._reader.is_running
    
    # =========================================================================
    # DATA ACCESS - Zugriff auf Sensordaten
    # =========================================================================
    
    def get_targets(self) -> List[TargetData]:
        """
        Gibt die aktuell erkannten Ziele zurück.
        
        Kurzform für den Zugriff auf die Zielliste des letzten Frames.
        
        Returns:
            List[TargetData]: Liste der erkannten Ziele (kann leer sein)
        
        Example:
            targets = provider.get_targets()
            for target in targets:
                print(f"Ziel: X={target.x}, Y={target.y}")
        """
        if self._reader:
            return self._reader.latest_targets
        return []
    
    def get_frame(self) -> Optional[SensorFrame]:
        """
        Gibt den aktuellen kompletten Frame zurück.
        
        Returns:
            SensorFrame | None: Der letzte Frame oder None
        
        Example:
            frame = provider.get_frame()
            if frame:
                print(f"Frame von {frame.timestamp}: {frame.target_count} Ziele")
        """
        if self._reader:
            return self._reader.latest_frame
        return None
    
    def get_history(self, count: Optional[int] = None) -> List[SensorFrame]:
        """
        Gibt die letzten N Frames zurück.
        
        Args:
            count: Anzahl der Frames (None = alle verfügbaren)
        
        Returns:
            List[SensorFrame]: Liste der Frames
        
        Example:
            # Letzte 10 Frames
            history = provider.get_history(10)
        """
        if self._reader:
            return self._reader.get_history(count)
        return []
    
    def get_statistics(self) -> dict:
        """
        Gibt Verbindungsstatistiken zurück.
        
        Returns:
            dict: Statistiken (frames_received, frames_per_second, etc.)
        
        Example:
            stats = provider.get_statistics()
            print(f"FPS: {stats['frames_per_second']:.1f}")
        """
        if self._reader:
            return self._reader.statistics
        return {
            'frames_received': 0,
            'frames_corrupted': 0,
            'runtime_seconds': 0,
            'frames_per_second': 0,
            'corruption_rate': 0
        }
    
    # =========================================================================
    # CALLBACKS - Registrierung von Benachrichtigungen
    # =========================================================================
    
    def register_callback(self, callback: Callable[[SensorFrame], None]):
        """
        Registriert einen Callback für neue Frames.
        
        HINWEIS: Der Reader muss bereits gestartet sein bevor
        Callbacks registriert werden können.
        
        Args:
            callback: Funktion die bei jedem neuen Frame aufgerufen wird
        
        Example:
            def on_new_data(frame):
                print(f"Neue Daten: {frame.target_count} Ziele")
            
            provider.register_callback(on_new_data)
        """
        if self._reader:
            self._reader.register_callback(callback)
        else:
            print("⚠️  Reader noch nicht gestartet. Callback kann nicht registriert werden.")
    
    def unregister_callback(self, callback: Callable):
        """
        Entfernt einen registrierten Callback.
        
        Args:
            callback: Der zu entfernende Callback
        """
        if self._reader:
            self._reader.unregister_callback(callback)
