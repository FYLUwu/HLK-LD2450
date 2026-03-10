# Drag & Drop Bugfixes

## Problem 1: Editor-Felder werden nicht aktualisiert beim Dragging
**Symptom**: Beim Verschieben/Resizen einer Zone auf dem Canvas bleiben die Werte im Bearbeitungsfenster unverändert.

**Lösung**:
1. Neue Methode `updateEditorFields(zone)` hinzugefügt
2. Im `handleCanvasMouseMove()` Event wird `updateEditorFields()` aufgerufen
3. Die Felder werden in Echtzeit während des Draggings aktualisiert

**Geänderte Dateien**:
- `static/app.js`: Methode `updateEditorFields()` hinzugefügt
- `static/app.js`: `handleCanvasMouseMove()` ruft nun `updateEditorFields()` auf

## Problem 2: Gespeicherte Zonen werden auf Ursprungsposition zurückgesetzt
**Symptom**: Nach dem Klick auf "Speichern" im Editor springt die Zone zur ursprünglichen Position zurück.

**Root Cause**: 
- `saveZone()` ruft `loadZones()` auf, um die Zone vom Server neu zu laden
- `loadZones()` überschreibt das `zones` Array komplett
- Die Referenzen `selectedZone` und `editingZone` zeigten auf die **alten** Objekte
- Beim nächsten Render wurden die alten Werte aus den veralteten Referenzen verwendet

**Lösung**:
1. `loadZones()` aktualisiert jetzt die Referenzen:
   ```javascript
   // Update references if zones were reloaded
   if (this.selectedZone) {
       const updated = this.zones.find(z => z.id === this.selectedZone.id);
       if (updated) {
           this.selectedZone = updated;
       }
   }
   if (this.editingZone) {
       const updated = this.zones.find(z => z.id === this.editingZone.id);
       if (updated) {
           this.editingZone = updated;
           this.updateEditorFields(updated);
       }
   }
   ```

2. `handleCanvasMouseUp()` aktualisiert `editingZone` beim Revert:
   ```javascript
   if (!success) {
       this.zones[zoneIndex] = this.zoneBeforeDrag;
       this.selectedZone = this.zoneBeforeDrag;
       this.editingZone = this.zoneBeforeDrag;  // NEU
       this.updateEditorFields(this.zoneBeforeDrag);  // NEU
   }
   ```

3. `handleCanvasMouseLeave()` macht das gleiche für Abbruch-Fall

**Geänderte Dateien**:
- `static/app.js`: `loadZones()` aktualisiert jetzt Referenzen
- `static/app.js`: `handleCanvasMouseUp()` aktualisiert `editingZone`
- `static/app.js`: `handleCanvasMouseLeave()` aktualisiert `editingZone`

## Zusammenfassung

**Was war das Problem?**
JavaScript Objekt-Referenzen wurden nicht synchron gehalten, wenn das Array neu geladen wurde.

**Was wurde gefixt?**
1. Editor-Felder aktualisieren sich live während des Draggings
2. Referenzen bleiben nach dem Speichern/Neuladen gültig
3. Revert-Funktionalität (bei Fehler oder Cancel) funktioniert korrekt

## Test-Szenario
1. Zone auf Canvas auswählen
2. Editor öffnet sich → zeigt Werte
3. Zone auf Canvas verschieben → Editor-Werte aktualisieren sich live ✅
4. Maustaste loslassen → Auto-Save
5. Zone bleibt an neuer Position ✅
6. "Speichern" im Editor klicken → Zone bleibt wo sie ist ✅
