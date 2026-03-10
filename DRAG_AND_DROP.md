# Drag & Drop Funktionalität - Implementierungsdetails

## Neue Features

### 1. Zone verschieben (Move)
- **Aktivierung**: Mit der Maus innerhalb einer ausgewählten Zone klicken (aber nicht auf einem Handle)
- **Cursor**: Ändert sich zu `move` wenn über der Zone
- **Verhalten**: 
  - Komplette Zone wird verschoben
  - Rastet am Grid ein wenn "Am Raster einrasten" aktiviert ist
  - Auto-Save nach dem Loslassen

### 2. Zone resizen
- **8 Resize-Handles** (16x16 Pixel):
  - **4 Ecken**: Top-Left, Top-Right, Bottom-Left, Bottom-Right
  - **4 Seiten**: Top, Right, Bottom, Left
- **Cursor-Typen**:
  - Ecken: `nwse-resize` / `nesw-resize`
  - Seiten: `ns-resize` / `ew-resize`
- **Verhalten**:
  - Handles werden rot hervorgehoben beim Hover
  - Rastet am Grid ein wenn aktiviert
  - Auto-Save nach dem Loslassen

## Technische Implementierung

### Neue Eigenschaften im `ZoneManagementApp`:
```javascript
this.draggingZone = null;          // Currently dragging zone
this.dragMode = null;              // 'move' or 'resize-*'
this.zoneBeforeDrag = null;        // Original state (for revert)
this.hoverHandle = null;           // Currently hovered handle
this.handleSize = 16;              // Handle size in pixels
```

### Neue Methoden:
- `getHandleAtPosition(zone, px, py)` - Findet Handle an Position
- `isPointInZone(zone, px, py)` - Prüft ob Punkt in Zone
- `getCursorForPosition(zone, px, py)` - Bestimmt richtigen Cursor
- `updateCursor(px, py)` - Aktualisiert Canvas-Cursor

### Event-Handler:
- `handleCanvasMouseMove()` - Drag-Operation + Cursor-Update
- `handleCanvasMouseDown()` - Start Drag (Move oder Resize)
- `handleCanvasMouseUp()` - Ende Drag + Auto-Save
- `handleCanvasMouseLeave()` - Cancel Drag wenn Maus Canvas verlässt

### Visuals:
- Resize-Handles mit weißem Outline für bessere Sichtbarkeit
- Hover-Effect: Dunkleres Rot beim Überfahren
- 8 Handles statt 4 für mehr Flexibilität

## Benutzer-Flow

1. **Zone auswählen**: Klick auf Zone
2. **Move oder Resize wählen**:
   - Move: Klick in Zone (Cursor wird zu 'move')
   - Resize: Klick auf Handle (Cursor zeigt Resize-Richtung)
3. **Dragging**: Maus bewegen während Maustaste gedrückt
4. **Release**: Maustaste loslassen → Auto-Save
5. **Abbruch**: Maus aus Canvas bewegen → Änderungen verworfen

## Grid-Snapping
- Funktioniert für Move und Resize
- Kann mit Checkbox "Am Raster einrasten" aktiviert/deaktiviert werden
- Grid-Größe: 500mm

## Error Handling
- Bei Save-Fehler: Revert zur Original-Position + Alert
- Bei Mouse-Leave: Cancel Drag + Revert
- Min/Max Vertauschung wird automatisch korrigiert
