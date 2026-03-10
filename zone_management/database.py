"""
SQLite Datenbank-Manager für Zone Persistenz

Verwaltet die persistente Speicherung von Zonen-Konfigurationen
in einer SQLite Datenbank. Verwendet async I/O für nicht-blockierende
Operationen.
"""

import aiosqlite
import asyncio
from typing import List, Optional
from pathlib import Path
from .models import Zone


class ZoneDatabase:
    """
    Async SQLite Datenbank-Manager für Zonen.
    
    Verwaltet das Schema und CRUD-Operationen für Zonen in einer
    SQLite Datenbank. Alle Operationen sind async und nicht-blockierend.
    
    Schema:
        zones (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            x_min INTEGER NOT NULL,
            x_max INTEGER NOT NULL,
            y_min INTEGER NOT NULL,
            y_max INTEGER NOT NULL,
            enabled INTEGER NOT NULL DEFAULT 1
        )
    
    Example:
        db = ZoneDatabase('zones.db')
        await db.initialize()
        
        # Zone erstellen
        zone = Zone(id=1, name="Eingang", x_min=-500, x_max=500, 
                    y_min=1500, y_max=2500)
        await db.save_zone(zone)
        
        # Zonen laden
        zones = await db.get_all_zones()
    """
    
    def __init__(self, db_path: str = "zones.db"):
        """
        Initialisiert den Database Manager.
        
        Args:
            db_path: Pfad zur SQLite Datenbank-Datei
        """
        self.db_path = Path(db_path)
        self._lock = asyncio.Lock()
    
    async def initialize(self):
        """
        Initialisiert die Datenbank und erstellt das Schema.
        
        Erstellt die Tabelle falls sie noch nicht existiert.
        Diese Methode ist idempotent und kann mehrfach aufgerufen werden.
        """
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS zones (
                    id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    x_min INTEGER NOT NULL,
                    x_max INTEGER NOT NULL,
                    y_min INTEGER NOT NULL,
                    y_max INTEGER NOT NULL,
                    enabled INTEGER NOT NULL DEFAULT 1
                )
            """)
            await db.commit()
    
    async def save_zone(self, zone: Zone) -> bool:
        """
        Speichert oder aktualisiert eine Zone.
        
        Verwendet INSERT OR REPLACE um sowohl neue Zonen zu erstellen
        als auch bestehende zu aktualisieren.
        
        Args:
            zone: Die zu speichernde Zone
        
        Returns:
            bool: True bei Erfolg
        """
        async with self._lock:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute("""
                    INSERT OR REPLACE INTO zones 
                    (id, name, x_min, x_max, y_min, y_max, enabled)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    zone.id,
                    zone.name,
                    zone.x_min,
                    zone.x_max,
                    zone.y_min,
                    zone.y_max,
                    1 if zone.enabled else 0
                ))
                await db.commit()
        return True
    
    async def get_zone(self, zone_id: int) -> Optional[Zone]:
        """
        Lädt eine Zone anhand ihrer ID.
        
        Args:
            zone_id: ID der zu ladenden Zone
        
        Returns:
            Zone | None: Die Zone oder None wenn nicht gefunden
        """
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM zones WHERE id = ?", (zone_id,)
            ) as cursor:
                row = await cursor.fetchone()
                if row:
                    return Zone(
                        id=row['id'],
                        name=row['name'],
                        x_min=row['x_min'],
                        x_max=row['x_max'],
                        y_min=row['y_min'],
                        y_max=row['y_max'],
                        enabled=bool(row['enabled'])
                    )
        return None
    
    async def get_all_zones(self) -> List[Zone]:
        """
        Lädt alle Zonen aus der Datenbank.
        
        Returns:
            List[Zone]: Liste aller Zonen (kann leer sein)
        """
        zones = []
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM zones ORDER BY id") as cursor:
                async for row in cursor:
                    zones.append(Zone(
                        id=row['id'],
                        name=row['name'],
                        x_min=row['x_min'],
                        x_max=row['x_max'],
                        y_min=row['y_min'],
                        y_max=row['y_max'],
                        enabled=bool(row['enabled'])
                    ))
        return zones
    
    async def get_enabled_zones(self) -> List[Zone]:
        """
        Lädt nur aktivierte Zonen.
        
        Returns:
            List[Zone]: Liste der aktivierten Zonen
        """
        zones = []
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM zones WHERE enabled = 1 ORDER BY id"
            ) as cursor:
                async for row in cursor:
                    zones.append(Zone(
                        id=row['id'],
                        name=row['name'],
                        x_min=row['x_min'],
                        x_max=row['x_max'],
                        y_min=row['y_min'],
                        y_max=row['y_max'],
                        enabled=True
                    ))
        return zones
    
    async def delete_zone(self, zone_id: int) -> bool:
        """
        Löscht eine Zone.
        
        Args:
            zone_id: ID der zu löschenden Zone
        
        Returns:
            bool: True wenn Zone gelöscht wurde, False wenn nicht gefunden
        """
        async with self._lock:
            async with aiosqlite.connect(self.db_path) as db:
                cursor = await db.execute(
                    "DELETE FROM zones WHERE id = ?", (zone_id,)
                )
                await db.commit()
                return cursor.rowcount > 0
    
    async def update_zone_status(self, zone_id: int, enabled: bool) -> bool:
        """
        Aktiviert oder deaktiviert eine Zone.
        
        Args:
            zone_id: ID der Zone
            enabled: Neuer Status
        
        Returns:
            bool: True bei Erfolg
        """
        async with self._lock:
            async with aiosqlite.connect(self.db_path) as db:
                cursor = await db.execute(
                    "UPDATE zones SET enabled = ? WHERE id = ?",
                    (1 if enabled else 0, zone_id)
                )
                await db.commit()
                return cursor.rowcount > 0
    
    async def zone_exists(self, zone_id: int) -> bool:
        """
        Prüft ob eine Zone existiert.
        
        Args:
            zone_id: ID der zu prüfenden Zone
        
        Returns:
            bool: True wenn Zone existiert
        """
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT COUNT(*) FROM zones WHERE id = ?", (zone_id,)
            ) as cursor:
                row = await cursor.fetchone()
                return row[0] > 0
    
    async def get_next_zone_id(self) -> int:
        """
        Ermittelt die nächste verfügbare Zone-ID.
        
        Returns:
            int: Nächste freie Zone-ID
        """
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT MAX(id) FROM zones"
            ) as cursor:
                row = await cursor.fetchone()
                return (row[0] or 0) + 1
    
    async def clear_all_zones(self) -> bool:
        """
        Löscht alle Zonen aus der Datenbank.
        
        WARNUNG: Diese Operation ist nicht umkehrbar!
        
        Returns:
            bool: True bei Erfolg
        """
        async with self._lock:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute("DELETE FROM zones")
                await db.commit()
        return True
