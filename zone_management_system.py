#!/usr/bin/env python3
"""
HLK-LD2450 Zone Management System

Hauptanwendung die alle Komponenten integriert:
- Sensor-Daten lesen
- Zonen verwalten
- MQTT Publishing
- Web-Interface
"""

import asyncio
import signal
import sys
from pathlib import Path

import uvicorn

from ld2450_async.provider import LD2450DataProvider
from zone_management.config_manager import ConfigManager
from zone_management.database import ZoneDatabase
from zone_management.zone_manager import ZoneManager
from zone_management.mqtt_publisher import MQTTPublisher
from zone_management.web_server import WebServer


class ZoneManagementSystem:
    """
    Hauptklasse des Zone Management Systems.
    
    Integriert alle Komponenten und koordiniert deren Zusammenarbeit:
    - Sensor Data Provider (LD2450)
    - Zone Manager
    - MQTT Publisher
    - Web Server
    
    Alle Operationen sind non-blocking und verwenden asyncio.
    
    Example:
        system = ZoneManagementSystem()
        await system.run()
    """
    
    def __init__(self, config_path: str = "config.json"):
        """
        Initialisiert das System.
        
        Args:
            config_path: Pfad zur Konfigurationsdatei
        """
        self.config_mgr = ConfigManager(config_path)
        self.config_mgr.load()
        
        # Komponenten
        self.sensor_provider: LD2450DataProvider = None
        self.database: ZoneDatabase = None
        self.zone_manager: ZoneManager = None
        self.mqtt_publisher: MQTTPublisher = None
        self.web_server: WebServer = None
        
        # Tasks
        self.tasks = []
        self.running = False
    
    async def initialize(self):
        """
        Initialisiert alle Komponenten.
        """
        print("=== HLK-LD2450 Zone Management System ===\n")
        
        # Database
        print("Initialisiere Datenbank...")
        db_path = self.config_mgr.get_zones_database()
        self.database = ZoneDatabase(db_path)
        await self.database.initialize()
        print(f"✓ Datenbank: {db_path}")
        
        # Zone Manager
        print("Initialisiere Zone Manager...")
        self.zone_manager = ZoneManager(self.database)
        await self.zone_manager.load_zones()
        zones = await self.zone_manager.get_all_zones()
        print(f"✓ Zone Manager: {len(zones)} Zonen geladen")
        
        # MQTT Publisher
        print("Initialisiere MQTT Publisher...")
        mqtt_config = self.config_mgr.load_mqtt_config()
        update_interval = self.config_mgr.get_target_update_interval()
        self.mqtt_publisher = MQTTPublisher(mqtt_config, update_interval)
        
        try:
            await self.mqtt_publisher.connect()
            await self.mqtt_publisher.publish_status("online")
            print(f"✓ MQTT: {mqtt_config.broker_host}:{mqtt_config.broker_port}")
        except Exception as e:
            print(f"⚠ MQTT Verbindung fehlgeschlagen: {e}")
            print("  System läuft ohne MQTT weiter...")
            self.mqtt_publisher = None
        
        # Sensor Data Provider
        print("Initialisiere Sensor...")
        sensor_port = self.config_mgr.get_sensor_port()
        sensor_baudrate = self.config_mgr.get_sensor_baudrate()
        self.sensor_provider = LD2450DataProvider.get_instance()
        
        try:
            # Sensor als Background Task starten
            sensor_task = self.sensor_provider.start_background(
                sensor_port, 
                sensor_baudrate
            )
            self.tasks.append(sensor_task)
            
            # Kurz warten um zu sehen ob Verbindung funktioniert
            await asyncio.sleep(0.5)
            if self.sensor_provider.is_running:
                print(f"✓ Sensor: {sensor_port} @ {sensor_baudrate}")
            else:
                raise Exception("Sensor konnte nicht gestartet werden")
                
        except Exception as e:
            print(f"⚠ Sensor Verbindung fehlgeschlagen: {e}")
            print("  System läuft ohne Sensor weiter (Demo-Modus)...")
            self.sensor_provider = None
        
        # Web Server
        print("Initialisiere Web-Server...")
        self.web_server = WebServer(self.zone_manager)
        web_host = self.config_mgr.get_web_host()
        web_port = self.config_mgr.get_web_port()
        print(f"✓ Web-Server: http://{web_host}:{web_port}")
        
        # Callbacks registrieren
        self._register_callbacks()
        
        print("\n=== System bereit ===\n")
    
    def _register_callbacks(self):
        """
        Registriert Callbacks zwischen Komponenten.
        """
        # Sensor -> Zone Manager: Neue Frames verarbeiten
        if self.sensor_provider:
            def on_sensor_frame(frame):
                asyncio.create_task(self.zone_manager.process_frame(frame))
            
            self.sensor_provider.register_callback(on_sensor_frame)
        
        # Sensor -> MQTT: Target-Positionen aktualisieren
        if self.sensor_provider and self.mqtt_publisher:
            def on_sensor_update(frame):
                self.mqtt_publisher.update_targets(frame.targets)
            
            self.sensor_provider.register_callback(on_sensor_update)
        
        # Sensor -> Web: Target-Positionen aktualisieren
        if self.sensor_provider and self.web_server:
            def on_sensor_web(frame):
                self.web_server.update_targets(frame.targets)
            
            self.sensor_provider.register_callback(on_sensor_web)
        
        # Zone Manager -> MQTT: Occupancy-Änderungen publishen
        if self.mqtt_publisher:
            def on_occupancy_change(occupancy):
                asyncio.create_task(
                    self.mqtt_publisher.publish_zone_occupancy(occupancy)
                )
            
            self.zone_manager.register_occupancy_callback(on_occupancy_change)
        
        # Zone Manager -> Web: Occupancy-Änderungen broadcasten
        if self.web_server:
            def on_occupancy_web(occupancy):
                asyncio.create_task(
                    self.web_server.broadcast_occupancy(occupancy)
                )
            
            self.zone_manager.register_occupancy_callback(on_occupancy_web)
    
    async def run(self):
        """
        Startet das System.
        
        Läuft bis Strg+C gedrückt wird oder ein Fehler auftritt.
        """
        await self.initialize()
        
        self.running = True
        
        try:
            # MQTT Background Publishing starten
            if self.mqtt_publisher:
                mqtt_task = asyncio.create_task(
                    self.mqtt_publisher.start_background_publishing()
                )
                self.tasks.append(mqtt_task)
            
            # Web-Server starten
            web_host = self.config_mgr.get_web_host()
            web_port = self.config_mgr.get_web_port()
            
            config = uvicorn.Config(
                self.web_server.app,
                host=web_host,
                port=web_port,
                log_level="info"
            )
            server = uvicorn.Server(config)
            
            # Server als Task laufen lassen
            server_task = asyncio.create_task(server.serve())
            self.tasks.append(server_task)
            
            # Warten bis Tasks beendet werden
            await asyncio.gather(*self.tasks, return_exceptions=True)
            
        except KeyboardInterrupt:
            print("\n\nShutdown angefordert...")
        except Exception as e:
            print(f"\nFehler: {e}")
        finally:
            await self.shutdown()
    
    async def shutdown(self):
        """
        Fährt das System sauber herunter.
        """
        print("Fahre System herunter...")
        
        self.running = False
        
        # MQTT offline status
        if self.mqtt_publisher:
            try:
                await self.mqtt_publisher.publish_status("offline")
                await self.mqtt_publisher.disconnect()
            except:
                pass
        
        # Sensor stoppen
        if self.sensor_provider:
            try:
                self.sensor_provider.stop()
            except:
                pass
        
        # Tasks canceln
        for task in self.tasks:
            if not task.done():
                task.cancel()
        
        # Auf Tasks warten
        if self.tasks:
            await asyncio.gather(*self.tasks, return_exceptions=True)
        
        print("✓ System heruntergefahren")


async def main():
    """
    Main Entry Point
    """
    # Konfigurationspfad aus Argumenten
    config_path = sys.argv[1] if len(sys.argv) > 1 else "config.json"
    
    # System erstellen und starten
    system = ZoneManagementSystem(config_path)
    
    # Signal Handler für sauberen Shutdown
    def signal_handler(sig, frame):
        print("\nSignal empfangen, beende...")
        # asyncio Event Loop stoppen
        for task in asyncio.all_tasks():
            task.cancel()
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    # System starten
    await system.run()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nBeendet.")
    except Exception as e:
        print(f"Fataler Fehler: {e}")
        sys.exit(1)
