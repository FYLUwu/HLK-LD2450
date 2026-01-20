#!/usr/bin/env python3
"""
Beispiel 4: Asynchrone Callbacks

Dieses Beispiel zeigt die Verwendung von asynchronen Callbacks
für aufwändige Operationen wie Netzwerk-IO oder Datenbankzugriffe.

Unterschied zu synchronen Callbacks:
- Synchron: Blockiert den Reader kurz, sollte < 10ms dauern
- Asynchron: Läuft als separater Task, kann beliebig lange dauern
"""

import asyncio
import sys
import os
import json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ld2450_async import LD2450AsyncReader, SensorFrame, TargetData


# =============================================================================
# Synchrone Callbacks (schnelle Operationen)
# =============================================================================

def quick_logger(frame: SensorFrame):
    """
    Schneller synchroner Callback für einfaches Logging.
    
    Dieser Callback sollte sehr schnell ausführen (< 10ms)
    da er den Reader-Loop blockiert.
    
    Args:
        frame: Der neue SensorFrame
    """
    if frame.has_targets:
        print(f"⚡ [Quick] {frame.target_count} Ziel(e)")


def alert_checker(frame: SensorFrame, threshold: float = 300):
    """
    Prüft ob ein Ziel unter einer Schwelle ist.
    
    Demonstriert Callbacks mit zusätzlichen Parametern
    (über Lambda oder functools.partial).
    
    Args:
        frame: Der neue SensorFrame
        threshold: Alarm-Schwelle in mm
    """
    if frame.has_targets:
        nearest = frame.nearest_target
        if nearest and nearest.distance < threshold:
            print(f"🚨 [Alert] WARNUNG: Ziel bei {nearest.distance:.0f}mm!")


# =============================================================================
# Asynchrone Callbacks (aufwändige Operationen)
# =============================================================================

async def simulate_network_send(frame: SensorFrame):
    """
    Simuliert das Senden von Daten über ein Netzwerk.
    
    Asynchrone Callbacks eignen sich für:
    - HTTP-Requests
    - WebSocket-Nachrichten
    - MQTT-Publishes
    
    Args:
        frame: Der neue SensorFrame
    """
    if not frame.has_targets:
        return
    
    # Daten für Übertragung vorbereiten
    payload = {
        "timestamp": frame.timestamp,
        "targets": [
            {"x": t.x, "y": t.y, "speed": t.speed}
            for t in frame.targets
        ]
    }
    
    # Simuliere Netzwerk-Latenz (50-100ms)
    await asyncio.sleep(0.05 + 0.05 * (frame.target_count / 3))
    
    print(f"📤 [Network] Gesendet: {json.dumps(payload)}")


async def simulate_database_insert(frame: SensorFrame):
    """
    Simuliert einen Datenbank-Insert.
    
    Asynchrone Callbacks eignen sich für:
    - SQL/NoSQL Inserts
    - Logging in Dateien
    - Cloud-Service Calls
    
    Args:
        frame: Der neue SensorFrame
    """
    if not frame.has_targets:
        return
    
    # Simuliere DB-Operation (20-50ms)
    await asyncio.sleep(0.02 + 0.01 * frame.target_count)
    
    print(f"💾 [Database] Gespeichert: Frame mit {frame.target_count} Zielen")


async def simulate_ml_inference(frame: SensorFrame):
    """
    Simuliert eine ML-Inferenz auf den Sensordaten.
    
    Zeigt wie rechenintensive Operationen asynchron
    ausgeführt werden können.
    
    Args:
        frame: Der neue SensorFrame
    """
    if not frame.has_targets:
        return
    
    # Simuliere ML-Verarbeitung (100-200ms)
    await asyncio.sleep(0.1 + 0.033 * frame.target_count)
    
    # Simuliertes Ergebnis
    if frame.nearest_target:
        is_approaching = frame.nearest_target.is_approaching
        confidence = 0.85 + 0.05 * (1 if is_approaching else 0)
        
        print(f"🧠 [ML] Prediction: "
              f"{'Approaching' if is_approaching else 'Departing'} "
              f"(confidence: {confidence:.0%})")


# =============================================================================
# Kombinierter Callback-Handler
# =============================================================================

class CallbackAggregator:
    """
    Sammelt Daten von mehreren Frames und führt Batch-Operationen aus.
    
    Nützlich wenn nicht jeder einzelne Frame verarbeitet werden muss,
    sondern nur aggregierte Daten.
    """
    
    def __init__(self, batch_size: int = 10):
        """
        Args:
            batch_size: Anzahl Frames pro Batch
        """
        self.batch_size = batch_size
        self.buffer: list[SensorFrame] = []
    
    def on_frame(self, frame: SensorFrame):
        """
        Synchroner Callback der Frames sammelt.
        
        Args:
            frame: Der neue SensorFrame
        """
        self.buffer.append(frame)
        
        if len(self.buffer) >= self.batch_size:
            # Batch ist voll - Verarbeitung anstoßen
            asyncio.create_task(self._process_batch())
    
    async def _process_batch(self):
        """Verarbeitet einen Batch von Frames."""
        batch = self.buffer[:self.batch_size]
        self.buffer = self.buffer[self.batch_size:]
        
        # Batch-Statistiken berechnen
        total_targets = sum(f.target_count for f in batch)
        avg_targets = total_targets / len(batch)
        
        all_distances = [
            t.distance 
            for f in batch 
            for t in f.targets 
            if t.is_valid
        ]
        
        if all_distances:
            min_dist = min(all_distances)
            max_dist = max(all_distances)
            avg_dist = sum(all_distances) / len(all_distances)
        else:
            min_dist = max_dist = avg_dist = 0
        
        # Simuliere Batch-Speicherung
        await asyncio.sleep(0.05)
        
        print(f"📦 [Batch] {len(batch)} Frames: "
              f"Ø {avg_targets:.1f} Ziele, "
              f"Distanz: {min_dist:.0f}-{max_dist:.0f}mm (Ø {avg_dist:.0f}mm)")


async def main():
    """
    Hauptfunktion - Demonstriert verschiedene Callback-Typen.
    """
    print("=" * 70)
    print("LD2450 AsyncReader - Callback Beispiele")
    print("=" * 70)
    print()
    print("Verschiedene Callback-Typen:")
    print("  ⚡ Synchron: Schnelles Logging, Alert-Checks")
    print("  📤 Async: Netzwerk-Senden (simuliert)")
    print("  💾 Async: Datenbank-Insert (simuliert)")
    print("  🧠 Async: ML-Inferenz (simuliert)")
    print("  📦 Batch: Aggregierte Verarbeitung")
    print()
    
    SERIAL_PORT = '/dev/ttyAMA0'
    BAUDRATE = 256000
    
    # Reader erstellen
    reader = LD2450AsyncReader(port=SERIAL_PORT, baudrate=BAUDRATE)
    
    # Batch-Aggregator erstellen
    aggregator = CallbackAggregator(batch_size=10)
    
    # -------------------------------------------------------------------------
    # Synchrone Callbacks registrieren
    # -------------------------------------------------------------------------
    reader.register_callback(quick_logger)
    
    # Callback mit Parameter über Lambda
    reader.register_callback(lambda f: alert_checker(f, threshold=400))
    
    # Aggregator-Callback
    reader.register_callback(aggregator.on_frame)
    
    # -------------------------------------------------------------------------
    # Asynchrone Callbacks registrieren
    # -------------------------------------------------------------------------
    reader.register_async_callback(simulate_network_send)
    reader.register_async_callback(simulate_database_insert)
    reader.register_async_callback(simulate_ml_inference)
    
    print("🚀 Starte Reader mit allen Callbacks...")
    print("-" * 70)
    
    try:
        await reader.start()
        
    except KeyboardInterrupt:
        print("\n\n⏹️  Beende...")
        reader.stop()
        
    except Exception as e:
        print(f"\n❌ Fehler: {e}")
        reader.stop()
    
    # Statistiken
    stats = reader.statistics
    print()
    print("=" * 70)
    print(f"📊 Statistiken: {stats['frames_received']} Frames @ "
          f"{stats['frames_per_second']:.1f} FPS")
    print("=" * 70)


if __name__ == "__main__":
    asyncio.run(main())
