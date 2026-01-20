#!/usr/bin/env python3
"""
Beispiel 1: Grundlegende Verwendung des LD2450 AsyncReaders

Dieses Beispiel zeigt die einfachste Form der Sensor-Nutzung:
- Reader erstellen und starten
- Daten über Callbacks empfangen
- Direkter Zugriff auf aktuelle Daten
"""

import asyncio
import sys
import os

# Füge das Hauptverzeichnis zum Pfad hinzu
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ld2450_async import LD2450AsyncReader, SensorFrame, TargetData


def on_new_frame(frame: SensorFrame):
    """
    Callback-Funktion die bei jedem neuen Frame aufgerufen wird.
    
    Diese Funktion wird synchron aufgerufen und sollte schnell
    ausgeführt werden um den Reader nicht zu blockieren.
    
    Args:
        frame: Der neue SensorFrame mit allen erkannten Zielen
    """
    if frame.has_targets:
        print(f"\n📡 Frame empfangen - {frame.target_count} Ziel(e) erkannt:")
        
        for i, target in enumerate(frame.targets, 1):
            # Richtungsanzeige basierend auf Geschwindigkeit
            if target.speed < 0:
                direction = "← nähert sich"
            elif target.speed > 0:
                direction = "→ entfernt sich"
            else:
                direction = "○ statisch"
            
            print(f"  Ziel {i}: "
                  f"Position=({target.x:+5d}, {target.y:5d})mm, "
                  f"Distanz={target.distance:6.0f}mm, "
                  f"Winkel={target.angle:+5.1f}°, "
                  f"Speed={target.speed:+4d}cm/s {direction}")
    else:
        # Optional: Ausgabe wenn keine Ziele erkannt
        print(".", end="", flush=True)


async def main():
    """
    Hauptfunktion - Startet den Reader und verarbeitet Daten.
    """
    print("=" * 60)
    print("LD2450 AsyncReader - Grundlegendes Beispiel")
    print("=" * 60)
    print()
    
    # Konfiguration
    SERIAL_PORT = '/dev/ttyAMA0'  # Anpassen an Ihr System
    BAUDRATE = 256000
    
    print(f"🔧 Konfiguration:")
    print(f"   Port: {SERIAL_PORT}")
    print(f"   Baudrate: {BAUDRATE}")
    print()
    
    # Reader erstellen
    reader = LD2450AsyncReader(
        port=SERIAL_PORT,
        baudrate=BAUDRATE,
        history_size=50  # Speichert die letzten 50 Frames
    )
    
    # Callback registrieren
    reader.register_callback(on_new_frame)
    
    print("📊 Drücken Sie Ctrl+C zum Beenden")
    print("-" * 60)
    
    try:
        # Reader starten (blockiert bis stop() aufgerufen wird)
        await reader.start()
        
    except KeyboardInterrupt:
        print("\n\n⏹️  Beende auf Benutzeranfrage...")
        reader.stop()
        
    except Exception as e:
        print(f"\n❌ Fehler: {e}")
        
    finally:
        # Statistiken ausgeben
        stats = reader.statistics
        print()
        print("=" * 60)
        print("📈 Statistiken:")
        print(f"   Laufzeit: {stats['runtime_seconds']:.1f} Sekunden")
        print(f"   Frames empfangen: {stats['frames_received']}")
        print(f"   Frames fehlerhaft: {stats['frames_corrupted']}")
        print(f"   Durchschnittliche FPS: {stats['frames_per_second']:.1f}")
        print(f"   Fehlerrate: {stats['corruption_rate']*100:.2f}%")
        print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
