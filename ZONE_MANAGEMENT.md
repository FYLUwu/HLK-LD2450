# HLK-LD2450 Zone Management System

Ein vollständiges Zone-Management-System für den HLK-LD2450 mmWave Radar-Sensor mit Web-Interface und MQTT-Integration.

## Features

- **Zonen-Verwaltung**: Rechteckige Zonen über Web-Interface definieren und bearbeiten
- **Web-Interface**: Interaktive 2D-Visualisierung mit Drag & Drop
- **MQTT Integration**: 
  - Target-Positionen alle 500ms: `sensors/hlk-2450/target_0`, `target_1`, `target_2`
  - Zone-Status bei Änderung: `sensors/hlk-2450/zones/zone_X` (true/false)
- **Echtzeit-Updates**: WebSocket-basierte Live-Aktualisierung
- **SQLite Persistenz**: Zonen-Konfigurationen werden dauerhaft gespeichert
- **Non-Blocking**: Vollständig async mit asyncio implementiert

## Architektur

Das System besteht aus mehreren strukturierten Klassen:

```
zone_management/
├── models.py           # Datenmodelle (Zone, ZoneOccupancy, MQTTConfig)
├── database.py         # SQLite Database Manager (async)
├── zone_manager.py     # Zonen-Logik & Kollisionserkennung
├── mqtt_publisher.py   # MQTT Client (async)
├── config_manager.py   # Konfigurations-Manager
└── web_server.py       # FastAPI Web-Server + WebSocket

static/
├── index.html          # Frontend HTML
├── style.css           # CSS Styling
└── app.js              # JavaScript (Canvas, API, WebSocket)

zone_management_system.py  # Hauptanwendung (integriert alle Komponenten)
```

## Installation

1. Dependencies installieren:
```bash
pip install -r requirements.txt
```

2. Konfiguration erstellen:
```bash
cp config.example.json config.json
```

3. Konfiguration anpassen:
```json
{
  "mqtt": {
    "broker_host": "localhost",
    "broker_port": 1883,
    "base_topic": "sensors/hlk-2450"
  },
  "sensor": {
    "port": "/dev/ttyUSB0",
    "baudrate": 256000
  },
  "web": {
    "host": "0.0.0.0",
    "port": 8000
  }
}
```

## Verwendung

### System starten

```bash
python3 zone_management_system.py
```

Oder mit eigener Config:
```bash
python3 zone_management_system.py /pfad/zu/config.json
```

### Web-Interface

Nach dem Start ist das Web-Interface verfügbar unter:
```
http://localhost:8000
```

**Funktionen:**
- Neue Zone erstellen: Button "Neue Zone" oder Doppelklick auf Canvas
- Zone bearbeiten: Klick auf Zone in der Liste
- Zone verschieben: Zone auswählen und auf Canvas ziehen (geplant)
- Echtzeit-Ansicht: Targets und Zone-Status werden live aktualisiert

### MQTT Topics

**Target-Positionen** (alle 500ms):
```
sensors/hlk-2450/target_0
sensors/hlk-2450/target_1  
sensors/hlk-2450/target_2
```

Format:
```json
{
  "x": 100,
  "y": 2000,
  "speed": -50,
  "distance": 2002.5,
  "angle": 2.9,
  "timestamp": 1234567890.123
}
```

Oder `null` wenn kein Target.

**Zone-Status** (bei Änderung):
```
sensors/hlk-2450/zones/zone_1
sensors/hlk-2450/zones/zone_2
...
```

Payload: `"true"` oder `"false"`

### REST API

- `GET /api/zones` - Alle Zonen abrufen
- `POST /api/zones` - Zone erstellen
- `PUT /api/zones/{id}` - Zone aktualisieren
- `DELETE /api/zones/{id}` - Zone löschen
- `GET /api/targets` - Aktuelle Targets
- `GET /api/occupancy` - Alle Zone-Status
- `GET /api/statistics` - Statistiken

### WebSocket

```javascript
const ws = new WebSocket('ws://localhost:8000/ws');

ws.onmessage = (event) => {
  const msg = JSON.parse(event.data);
  
  if (msg.type === 'targets') {
    console.log('Targets:', msg.data);
  }
  
  if (msg.type === 'occupancy') {
    console.log('Zone Status:', msg.data);
  }
};
```

## Koordinatensystem

Der Sensor verwendet Millimeter (mm):
- **Ursprung (0,0)**: Am Sensor
- **X-Achse**: Horizontal, positiv nach rechts (-4000 bis +4000mm)
- **Y-Achse**: Tiefe/Entfernung, positiv nach vorne (0 bis 6000mm)

## Beispiel: Home Assistant Integration

```yaml
mqtt:
  sensor:
    - name: "LD2450 Target 0"
      state_topic: "sensors/hlk-2450/target_0"
      value_template: "{{ value_json.distance | default(0) }}"
      unit_of_measurement: "mm"
      
  binary_sensor:
    - name: "Zone 1 Occupied"
      state_topic: "sensors/hlk-2450/zones/zone_1"
      payload_on: "true"
      payload_off: "false"
```

## Entwicklung

Alle Klassen sind vollständig dokumentiert und verwenden Type Hints.

**Non-Blocking Design:**
- Alle I/O-Operationen sind async
- Keine blocking operations (sleep, file I/O, network)
- Threading wird nicht verwendet

**Callback-System:**
- Zone Manager benachrichtigt bei Occupancy-Änderungen
- Callbacks können sync oder async sein
- Fehler in Callbacks crashen das System nicht

## Lizenz

Siehe LICENSE Datei im Root-Verzeichnis.
