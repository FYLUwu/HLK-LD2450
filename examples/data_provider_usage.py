#!/usr/bin/env python3
"""
Beispiel 3: Verwendung des LD2450DataProvider (Singleton)

Dieses Beispiel zeigt die Verwendung des Singleton Data Providers
für einfachen globalen Zugriff auf Sensordaten.

Vorteile des Data Providers:
- Keine Referenz-Weitergabe nötig
- Einfacher Zugriff aus beliebigen Modulen
- Ideal für Web-Server und modulare Anwendungen
"""

import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ld2450_async import LD2450DataProvider, SensorFrame


# =============================================================================
# Simulierte Module die auf Sensordaten zugreifen
# =============================================================================

async def web_api_simulation():
    """
    Simuliert einen Web-API Endpoint.
    
    In einer echten Anwendung würde dies ein Flask/FastAPI Handler sein.
    Der Provider ermöglicht Datenzugriff ohne explizite Reader-Referenz.
    """
    print("🌐 [Web-API] Gestartet")
    
    # Provider von überall abrufbar - keine Referenz nötig!
    provider = LD2450DataProvider.get_instance()
    
    while provider.is_running:
        # Simuliere API-Anfrage alle 2 Sekunden
        targets = provider.get_targets()
        
        # Simulierter JSON-Response
        response = {
            "target_count": len(targets),
            "targets": [
                {
                    "x": t.x,
                    "y": t.y,
                    "distance": round(t.distance),
                    "angle": round(t.angle, 1),
                    "speed": t.speed
                }
                for t in targets
            ]
        }
        
        print(f"🌐 [Web-API] Response: {response}")
        await asyncio.sleep(2)
    
    print("🌐 [Web-API] Beendet")


async def database_logger_simulation():
    """
    Simuliert einen Datenbank-Logger.
    
    Zeigt wie Daten periodisch gespeichert werden können.
    """
    print("💾 [DB-Logger] Gestartet")
    
    provider = LD2450DataProvider.get_instance()
    record_count = 0
    
    while provider.is_running:
        frame = provider.get_frame()
        
        if frame and frame.has_targets:
            # Simuliere Datenbank-Insert
            record_count += 1
            print(f"💾 [DB-Logger] Speichere Frame #{record_count}: "
                  f"{frame.target_count} Ziele @ {frame.timestamp:.3f}")
        
        await asyncio.sleep(1)
    
    print(f"💾 [DB-Logger] Beendet - {record_count} Records gespeichert")


async def analytics_module_simulation():
    """
    Simuliert ein Analytics-Modul.
    
    Analysiert die History-Daten für Trends.
    """
    print("📈 [Analytics] Gestartet")
    
    provider = LD2450DataProvider.get_instance()
    
    while provider.is_running:
        # Hole Statistiken
        stats = provider.get_statistics()
        history = provider.get_history(20)
        
        if history:
            # Analysiere Trends
            total_targets = sum(f.target_count for f in history)
            approaching = sum(
                1 for f in history 
                for t in f.targets 
                if t.is_approaching
            )
            
            print(f"📈 [Analytics] Letzte 20 Frames: "
                  f"{total_targets} Ziele total, "
                  f"{approaching} sich nähernd, "
                  f"FPS: {stats['frames_per_second']:.1f}")
        
        await asyncio.sleep(4)
    
    print("📈 [Analytics] Beendet")


async def main():
    """
    Hauptfunktion - Demonstriert den Data Provider.
    """
    print("=" * 70)
    print("LD2450 Data Provider - Singleton Beispiel")
    print("=" * 70)
    print()
    print("Der Data Provider ermöglicht globalen Zugriff auf Sensordaten")
    print("ohne explizite Referenz-Weitergabe.")
    print()
    print("Simulierte Module:")
    print("  1. Web-API (gibt JSON-Daten aus)")
    print("  2. DB-Logger (speichert Frames)")
    print("  3. Analytics (analysiert Trends)")
    print()
    
    SERIAL_PORT = '/dev/ttyAMA0'
    BAUDRATE = 256000
    
    # Provider-Instanz holen (Singleton)
    provider = LD2450DataProvider.get_instance()
    
    print(f"🔧 Starte Provider auf {SERIAL_PORT}...")
    print("-" * 70)
    
    # Reader als Background-Task starten
    reader_task = provider.start_background(
        port=SERIAL_PORT,
        baudrate=BAUDRATE,
        history_size=100
    )
    
    # Kurz warten bis Verbindung steht
    await asyncio.sleep(1)
    
    try:
        # Alle simulierten Module parallel starten
        await asyncio.gather(
            reader_task,
            web_api_simulation(),
            database_logger_simulation(),
            analytics_module_simulation(),
        )
        
    except KeyboardInterrupt:
        print("\n\n⏹️  Beende...")
        provider.stop()
        await asyncio.sleep(0.5)
        
    except Exception as e:
        print(f"\n❌ Fehler: {e}")
        provider.stop()
    
    # Finale Statistiken
    stats = provider.get_statistics()
    print()
    print("=" * 70)
    print("📊 Finale Statistiken:")
    print(f"   Frames empfangen: {stats['frames_received']}")
    print(f"   Durchschnittliche FPS: {stats['frames_per_second']:.1f}")
    print("=" * 70)


if __name__ == "__main__":
    asyncio.run(main())
