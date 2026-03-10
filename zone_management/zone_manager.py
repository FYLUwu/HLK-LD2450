"""
Zone Manager - Hauptlogik für Zonen-Management

Verwaltet die Zonen-Logik, Kollisionserkennung und Occupancy-Tracking.
Arbeitet nicht-blockierend mit asyncio.
"""

import asyncio
from typing import List, Dict, Callable, Optional
from collections import defaultdict

from .models import Zone, ZoneOccupancy
from .database import ZoneDatabase
from ld2450_async.models import TargetData, SensorFrame


class ZoneManager:
    """
    Verwaltet Zonen und überwacht Target-Occupancy.
    
    Der Zone Manager ist die zentrale Komponente für:
    - Laden und Speichern von Zonen
    - Prüfen ob Targets in Zonen sind
    - Benachrichtigen bei Statusänderungen
    - Tracking von Zone Occupancy
    
    Der Manager arbeitet vollständig async und blockiert nicht.
    
    Example:
        db = ZoneDatabase('zones.db')
        await db.initialize()
        
        manager = ZoneManager(db)
        await manager.load_zones()
        
        # Zone hinzufügen
        zone = Zone(id=1, name="Eingang", x_min=-500, x_max=500,
                    y_min=1500, y_max=2500)
        await manager.add_zone(zone)
        
        # Targets prüfen
        targets = [TargetData(x=100, y=2000, speed=0, distance_resolution=0)]
        await manager.process_targets(targets)
        
        # Callback für Änderungen
        def on_zone_change(occupancy: ZoneOccupancy):
            print(f"Zone {occupancy.zone_id}: {occupancy.occupied}")
        
        manager.register_occupancy_callback(on_zone_change)
    """
    
    def __init__(self, database: ZoneDatabase):
        """
        Initialisiert den Zone Manager.
        
        Args:
            database: Database Manager für Persistenz
        """
        self.db = database
        self._zones: Dict[int, Zone] = {}
        self._occupancy: Dict[int, ZoneOccupancy] = {}
        self._occupancy_callbacks: List[Callable[[ZoneOccupancy], None]] = []
        self._lock = asyncio.Lock()
    
    # =========================================================================
    # ZONE MANAGEMENT
    # =========================================================================
    
    async def load_zones(self):
        """
        Lädt alle Zonen aus der Datenbank.
        
        Initialisiert auch die Occupancy-Status für alle Zonen.
        """
        async with self._lock:
            zones = await self.db.get_all_zones()
            self._zones = {zone.id: zone for zone in zones}
            
            # Occupancy-Status für alle Zonen initialisieren
            for zone_id in self._zones.keys():
                if zone_id not in self._occupancy:
                    self._occupancy[zone_id] = ZoneOccupancy(zone_id=zone_id)
    
    async def add_zone(self, zone: Zone) -> bool:
        """
        Fügt eine neue Zone hinzu und speichert sie.
        
        Args:
            zone: Die hinzuzufügende Zone
        
        Returns:
            bool: True bei Erfolg
        """
        async with self._lock:
            # In DB speichern
            success = await self.db.save_zone(zone)
            if success:
                # In Memory Cache
                self._zones[zone.id] = zone
                # Occupancy initialisieren
                if zone.id not in self._occupancy:
                    self._occupancy[zone.id] = ZoneOccupancy(zone_id=zone.id)
        return success
    
    async def update_zone(self, zone: Zone) -> bool:
        """
        Aktualisiert eine existierende Zone.
        
        Args:
            zone: Die aktualisierte Zone
        
        Returns:
            bool: True bei Erfolg
        """
        async with self._lock:
            success = await self.db.save_zone(zone)
            if success:
                self._zones[zone.id] = zone
        return success
    
    async def delete_zone(self, zone_id: int) -> bool:
        """
        Löscht eine Zone.
        
        Args:
            zone_id: ID der zu löschenden Zone
        
        Returns:
            bool: True bei Erfolg
        """
        async with self._lock:
            success = await self.db.delete_zone(zone_id)
            if success:
                self._zones.pop(zone_id, None)
                self._occupancy.pop(zone_id, None)
        return success
    
    async def get_zone(self, zone_id: int) -> Optional[Zone]:
        """
        Gibt eine Zone zurück.
        
        Args:
            zone_id: ID der Zone
        
        Returns:
            Zone | None: Die Zone oder None
        """
        return self._zones.get(zone_id)
    
    async def get_all_zones(self) -> List[Zone]:
        """
        Gibt alle Zonen zurück.
        
        Returns:
            List[Zone]: Liste aller Zonen
        """
        return list(self._zones.values())
    
    async def get_enabled_zones(self) -> List[Zone]:
        """
        Gibt nur aktivierte Zonen zurück.
        
        Returns:
            List[Zone]: Liste aktivierter Zonen
        """
        return [z for z in self._zones.values() if z.enabled]
    
    # =========================================================================
    # OCCUPANCY TRACKING
    # =========================================================================
    
    async def process_targets(self, targets: List[TargetData]):
        """
        Verarbeitet Target-Daten und aktualisiert Occupancy-Status.
        
        Prüft für jede aktivierte Zone ob sich Targets darin befinden
        und feuert Callbacks bei Statusänderungen.
        
        Args:
            targets: Liste der aktuellen Targets
        """
        # Nur gültige Targets berücksichtigen
        valid_targets = [t for t in targets if t.is_valid]
        
        # Für jede aktivierte Zone prüfen
        enabled_zones = await self.get_enabled_zones()
        
        for zone in enabled_zones:
            # Welche Targets sind in dieser Zone?
            targets_in_zone = []
            for idx, target in enumerate(valid_targets):
                if zone.contains_point(target.x, target.y):
                    targets_in_zone.append(idx)
            
            # Occupancy aktualisieren
            occupancy = self._occupancy.get(zone.id)
            if occupancy:
                changed = occupancy.update(targets_in_zone)
                
                # Bei Änderung Callbacks feuern
                if changed:
                    await self._notify_occupancy_change(occupancy)
    
    async def process_frame(self, frame: SensorFrame):
        """
        Verarbeitet einen kompletten Sensor-Frame.
        
        Wrapper um process_targets() für SensorFrame Objekte.
        
        Args:
            frame: Der zu verarbeitende SensorFrame
        """
        await self.process_targets(frame.targets)
    
    def get_occupancy(self, zone_id: int) -> Optional[ZoneOccupancy]:
        """
        Gibt den Occupancy-Status einer Zone zurück.
        
        Args:
            zone_id: ID der Zone
        
        Returns:
            ZoneOccupancy | None: Status oder None
        """
        return self._occupancy.get(zone_id)
    
    def get_all_occupancy(self) -> Dict[int, ZoneOccupancy]:
        """
        Gibt alle Occupancy-Status zurück.
        
        Returns:
            Dict[int, ZoneOccupancy]: Dictionary zone_id -> occupancy
        """
        return self._occupancy.copy()
    
    def get_occupied_zones(self) -> List[int]:
        """
        Gibt IDs aller belegten Zonen zurück.
        
        Returns:
            List[int]: Liste der Zone-IDs mit mindestens einem Target
        """
        return [
            zone_id for zone_id, occ in self._occupancy.items()
            if occ.occupied
        ]
    
    # =========================================================================
    # CALLBACKS
    # =========================================================================
    
    def register_occupancy_callback(self, 
                                    callback: Callable[[ZoneOccupancy], None]):
        """
        Registriert einen Callback für Occupancy-Änderungen.
        
        Der Callback wird aufgerufen wenn sich der Belegungsstatus
        einer Zone ändert (occupied: False -> True oder True -> False).
        
        Args:
            callback: Funktion die bei Änderungen aufgerufen wird
        
        Example:
            def on_change(occupancy: ZoneOccupancy):
                if occupancy.occupied:
                    print(f"Zone {occupancy.zone_id} betreten!")
                else:
                    print(f"Zone {occupancy.zone_id} verlassen!")
            
            manager.register_occupancy_callback(on_change)
        """
        if callback not in self._occupancy_callbacks:
            self._occupancy_callbacks.append(callback)
    
    def unregister_occupancy_callback(self, 
                                      callback: Callable[[ZoneOccupancy], None]):
        """
        Entfernt einen Occupancy-Callback.
        
        Args:
            callback: Der zu entfernende Callback
        """
        if callback in self._occupancy_callbacks:
            self._occupancy_callbacks.remove(callback)
    
    async def _notify_occupancy_change(self, occupancy: ZoneOccupancy):
        """
        Benachrichtigt alle Callbacks über Statusänderung.
        
        Args:
            occupancy: Der geänderte Occupancy-Status
        """
        for callback in self._occupancy_callbacks:
            try:
                # Callback kann sync oder async sein
                result = callback(occupancy)
                if asyncio.iscoroutine(result):
                    await result
            except Exception as e:
                # Fehler in Callbacks sollten nicht den Manager crashen
                print(f"Error in occupancy callback: {e}")
    
    # =========================================================================
    # UTILITIES
    # =========================================================================
    
    def get_zones_for_target(self, target: TargetData) -> List[Zone]:
        """
        Findet alle Zonen die ein Target enthalten.
        
        Args:
            target: Das zu prüfende Target
        
        Returns:
            List[Zone]: Liste der Zonen die das Target enthalten
        """
        if not target.is_valid:
            return []
        
        zones = []
        for zone in self._zones.values():
            if zone.enabled and zone.contains_point(target.x, target.y):
                zones.append(zone)
        return zones
    
    def get_statistics(self) -> dict:
        """
        Gibt Statistiken über Zonen und Occupancy zurück.
        
        Returns:
            dict: Statistik-Daten
        """
        total_zones = len(self._zones)
        enabled_zones = len([z for z in self._zones.values() if z.enabled])
        occupied_zones = len(self.get_occupied_zones())
        
        return {
            'total_zones': total_zones,
            'enabled_zones': enabled_zones,
            'occupied_zones': occupied_zones,
            'empty_zones': enabled_zones - occupied_zones
        }
