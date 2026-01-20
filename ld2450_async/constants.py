"""
Konstanten für das LD2450 Protokoll

Dieses Modul enthält alle Protokoll-spezifischen Konstanten
und Konfigurationswerte für die Kommunikation mit dem LD2450 Sensor.
"""

# =============================================================================
# PROTOKOLL-KONSTANTEN
# =============================================================================

# Frame Header: Markiert den Beginn eines Daten-Frames vom Sensor
# Der Sensor sendet diese 4 Bytes am Anfang jedes Zielerfassungs-Frames
REPORT_HEADER = bytes.fromhex('AA FF 03 00')

# Frame Tail: Markiert das Ende eines Daten-Frames vom Sensor
# Der Sensor sendet diese 2 Bytes am Ende jedes Zielerfassungs-Frames
REPORT_TAIL = bytes.fromhex('55 CC')

# Größe eines kompletten Frames in Bytes
# Struktur: Header(4) + Target1(8) + Target2(8) + Target3(8) + Tail(2) = 30 Bytes
FRAME_SIZE = 30

# Anzahl der maximal gleichzeitig erfassbaren Ziele
MAX_TARGETS = 3

# Bytes pro Ziel im Frame
# Struktur: X(2) + Y(2) + Speed(2) + Resolution(2) = 8 Bytes
BYTES_PER_TARGET = 8


# =============================================================================
# STANDARD-KONFIGURATION
# =============================================================================

# Standard serieller Port (Linux/Raspberry Pi)
DEFAULT_PORT = '/dev/ttyAMA0'

# Standard Baudrate für LD2450 Kommunikation
# Der Sensor unterstützt: 9600, 19200, 38400, 57600, 115200, 230400, 256000, 460800
DEFAULT_BAUDRATE = 256000

# Standard-Größe des History-Buffers (Anzahl gespeicherter Frames)
DEFAULT_HISTORY_SIZE = 100

# Timeout für serielle Leseoperationen in Sekunden
READ_TIMEOUT = 1.0


# =============================================================================
# SERIAL_ASYNCIO VERFÜGBARKEIT
# =============================================================================

# Prüfen ob pyserial-asyncio installiert ist
try:
    import serial_asyncio
    ASYNC_SERIAL_AVAILABLE = True
except ImportError:
    ASYNC_SERIAL_AVAILABLE = False
    print("⚠️  Hinweis: 'pyserial-asyncio' nicht installiert.")
    print("   Installieren mit: pip install pyserial-asyncio")
