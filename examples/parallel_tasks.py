#!/usr/bin/env python3
"""
Beispiel 2: Parallele Tasks mit dem LD2450 AsyncReader

Dieses Beispiel demonstriert, wie der Sensor parallel zu anderen
asyncio-Tasks betrieben werden kann - das Kernfeature des AsyncReaders.

Anwendungsfälle:
- Web-Server der Sensordaten bereitstellt
- Mehrere Sensoren gleichzeitig auslesen
- Datenverarbeitung parallel zum Auslesen
"""

import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ld2450_async import LD2450AsyncReader, SensorFrame


async def data_processing_task(reader: LD2450AsyncReader):
    """
    Simuliert einen Datenverarbeitungs-Task der parallel läuft.
    
    Dieser Task greift periodisch auf die Sensordaten zu und
    führt eine Verarbeitung durch (hier: Statistik-Berechnung).
    
    Args:
        reader: Referenz auf den AsyncReader für Datenzugriff
    """
    print("🔄 Datenverarbeitungs-Task gestartet")
    
    while reader.is_running:
        # Hole die letzten 10 Frames aus der History
        recent_frames = reader.get_history(10)
        
        if recent_frames:
            # Berechne Statistiken
            total_targets = sum(f.target_count for f in recent_frames)
            avg_targets = total_targets / len(recent_frames)
            
            # Finde das nächste Ziel der letzten Frames
            all_targets = [t for f in recent_frames for t in f.targets]
            if all_targets:
                nearest = min(all_targets, key=lambda t: t.distance)
                print(f"📊 [Verarbeitung] Ø {avg_targets:.1f} Ziele/Frame, "
                      f"Nächstes: {nearest.distance:.0f}mm")
            else:
                print(f"📊 [Verarbeitung] Keine Ziele in den letzten {len(recent_frames)} Frames")
        
        # Warte 3 Sekunden bis zur nächsten Verarbeitung
        await asyncio.sleep(3)
    
    print("🔄 Datenverarbeitungs-Task beendet")


async def status_monitor_task(reader: LD2450AsyncReader):
    """
    Überwacht den Status des Readers und gibt Statistiken aus.
    
    Zeigt wie ein Monitoring-System parallel laufen kann.
    
    Args:
        reader: Referenz auf den AsyncReader
    """
    print("📡 Status-Monitor gestartet")
    
    while reader.is_running:
        stats = reader.statistics
        print(f"📡 [Monitor] FPS: {stats['frames_per_second']:.1f}, "
              f"Frames: {stats['frames_received']}, "
              f"Laufzeit: {stats['runtime_seconds']:.0f}s")
        
        await asyncio.sleep(5)
    
    print("📡 Status-Monitor beendet")


async def alert_system_task(reader: LD2450AsyncReader, alert_distance: float = 500):
    """
    Alarm-System das warnt wenn ein Ziel zu nahe kommt.
    
    Demonstriert wie ein Echtzeit-Überwachungssystem implementiert
    werden kann.
    
    Args:
        reader: Referenz auf den AsyncReader
        alert_distance: Mindestabstand in mm für Alarm
    """
    print(f"🚨 Alarm-System gestartet (Grenze: {alert_distance}mm)")
    
    last_alert_time = 0
    
    while reader.is_running:
        frame = reader.latest_frame
        
        if frame and frame.has_targets:
            nearest = frame.nearest_target
            
            if nearest and nearest.distance < alert_distance:
                current_time = asyncio.get_event_loop().time()
                
                # Verhindere Alarm-Spam (maximal alle 2 Sekunden)
                if current_time - last_alert_time > 2:
                    print(f"\n🚨🚨🚨 ALARM! Ziel bei {nearest.distance:.0f}mm! 🚨🚨🚨\n")
                    last_alert_time = current_time
        
        await asyncio.sleep(0.1)  # Schnelle Überprüfung
    
    print("🚨 Alarm-System beendet")


def simple_callback(frame: SensorFrame):
    """Einfacher Callback für Frame-Anzeige."""
    if frame.has_targets:
        targets_str = ", ".join(f"{t.distance:.0f}mm" for t in frame.targets)
        print(f"📥 [Callback] {frame.target_count} Ziel(e): {targets_str}")


async def main():
    """
    Hauptfunktion - Startet Reader und alle parallelen Tasks.
    """
    print("=" * 70)
    print("LD2450 AsyncReader - Parallele Tasks Beispiel")
    print("=" * 70)
    print()
    print("Dieses Beispiel zeigt wie mehrere Tasks parallel laufen können:")
    print("  1. Sensor-Reader (liest kontinuierlich Daten)")
    print("  2. Datenverarbeitung (analysiert alle 3 Sekunden)")
    print("  3. Status-Monitor (zeigt FPS alle 5 Sekunden)")
    print("  4. Alarm-System (warnt bei nahen Zielen)")
    print()
    
    SERIAL_PORT = '/dev/ttyAMA0'
    BAUDRATE = 256000
    
    # Reader erstellen
    reader = LD2450AsyncReader(port=SERIAL_PORT, baudrate=BAUDRATE)
    
    # Optionaler Callback für jeden Frame
    reader.register_callback(simple_callback)
    
    print("🚀 Starte alle Tasks parallel...")
    print("-" * 70)
    
    try:
        # Alle Tasks parallel ausführen mit asyncio.gather()
        await asyncio.gather(
            reader.start(),                           # Task 1: Reader
            data_processing_task(reader),             # Task 2: Verarbeitung
            status_monitor_task(reader),              # Task 3: Monitoring
            alert_system_task(reader, alert_distance=500),  # Task 4: Alarm
        )
        
    except KeyboardInterrupt:
        print("\n\n⏹️  Beende alle Tasks...")
        reader.stop()
        
        # Kurz warten damit alle Tasks sauber beenden können
        await asyncio.sleep(0.5)
        
    except Exception as e:
        print(f"\n❌ Fehler: {e}")
        reader.stop()
    
    print()
    print("=" * 70)
    print("Alle Tasks beendet.")
    print("=" * 70)


if __name__ == "__main__":
    asyncio.run(main())
