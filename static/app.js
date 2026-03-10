// HLK-LD2450 Zone Management Frontend

class ZoneManagementApp {
    constructor() {
        this.ws = null;
        this.zones = [];
        this.targets = [];
        this.occupancy = {};
        this.selectedZone = null;
        this.editingZone = null;
        this.draggingZone = null;
        this.dragMode = null; // 'move', 'resize-tl', 'resize-tr', 'resize-bl', 'resize-br', 'resize-t', 'resize-r', 'resize-b', 'resize-l'
        this.dragStart = { x: 0, y: 0 };
        this.zoneBeforeDrag = null; // Original zone state
        this.hoverHandle = null; // Currently hovered handle
        this.handleSize = 16; // Size of resize handles
        
        // Canvas settings
        this.canvas = document.getElementById('zoneCanvas');
        this.ctx = this.canvas.getContext('2d');
        this.scale = 0.15; // 0.15px per mm (6000mm = 900px)
        this.offsetX = 400; // Center X
        this.offsetY = 550; // Sensor near bottom
        this.gridSize = 500; // 500mm grid
        this.showGrid = true;
        this.snapToGrid = true;
        
        this.init();
    }
    
    init() {
        this.setupWebSocket();
        this.setupEventListeners();
        this.loadZones();
        this.draw();
    }
    
    // =========================================================================
    // WEBSOCKET
    // =========================================================================
    
    setupWebSocket() {
        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        const wsUrl = `${protocol}//${window.location.host}/ws`;
        
        this.ws = new WebSocket(wsUrl);
        
        this.ws.onopen = () => {
            console.log('WebSocket connected');
            this.updateConnectionStatus(true);
        };
        
        this.ws.onclose = () => {
            console.log('WebSocket disconnected');
            this.updateConnectionStatus(false);
            // Reconnect after 3 seconds
            setTimeout(() => this.setupWebSocket(), 3000);
        };
        
        this.ws.onerror = (error) => {
            console.error('WebSocket error:', error);
        };
        
        this.ws.onmessage = (event) => {
            const message = JSON.parse(event.data);
            this.handleWebSocketMessage(message);
        };
    }
    
    handleWebSocketMessage(message) {
        switch (message.type) {
            case 'zones':
                this.zones = message.data;
                this.renderZoneList();
                this.draw();
                break;
            case 'targets':
                this.targets = message.data;
                this.updateTargetInfo();
                this.draw();
                break;
            case 'occupancy':
                if (Array.isArray(message.data)) {
                    // Full update
                    this.occupancy = message.data;
                } else {
                    // Single zone update
                    this.occupancy[message.data.zone_id] = message.data;
                }
                this.renderZoneList();
                this.updateStatistics();
                this.draw();
                break;
        }
    }
    
    updateConnectionStatus(connected) {
        const indicator = document.getElementById('wsStatus');
        const text = document.getElementById('wsStatusText');
        
        if (connected) {
            indicator.classList.add('connected');
            indicator.classList.remove('disconnected');
            text.textContent = 'Verbunden';
        } else {
            indicator.classList.remove('connected');
            indicator.classList.add('disconnected');
            text.textContent = 'Getrennt';
        }
    }
    
    // =========================================================================
    // API CALLS
    // =========================================================================
    
    async loadZones() {
        try {
            const response = await fetch('/api/zones');
            this.zones = await response.json();
            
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
                    // Update editor fields with new data
                    this.updateEditorFields(updated);
                }
            }
            
            this.renderZoneList();
            this.updateStatistics();
            this.draw();
        } catch (error) {
            console.error('Failed to load zones:', error);
        }
    }
    
    async saveZone(zoneData) {
        try {
            const method = zoneData.id ? 'PUT' : 'POST';
            const url = zoneData.id ? `/api/zones/${zoneData.id}` : '/api/zones';
            
            const response = await fetch(url, {
                method: method,
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(zoneData)
            });
            
            if (response.ok) {
                await this.loadZones();
                return true;
            }
        } catch (error) {
            console.error('Failed to save zone:', error);
        }
        return false;
    }
    
    async deleteZone(zoneId) {
        if (!confirm('Zone wirklich löschen?')) return;
        
        try {
            const response = await fetch(`/api/zones/${zoneId}`, {
                method: 'DELETE'
            });
            
            if (response.ok) {
                await this.loadZones();
                this.closeEditor();
            }
        } catch (error) {
            console.error('Failed to delete zone:', error);
        }
    }
    
    // =========================================================================
    // UI UPDATES
    // =========================================================================
    
    renderZoneList() {
        const list = document.getElementById('zoneList');
        list.innerHTML = '';
        
        this.zones.forEach(zone => {
            const item = document.createElement('div');
            item.className = 'zone-item';
            if (!zone.enabled) item.classList.add('disabled');
            if (this.selectedZone && this.selectedZone.id === zone.id) {
                item.classList.add('active');
            }
            
            const occ = this.occupancy[zone.id];
            if (occ && occ.occupied) {
                item.classList.add('occupied');
            }
            
            item.innerHTML = `
                <div class="zone-item-header">
                    <span class="zone-item-name">${zone.name}</span>
                    <span class="zone-item-status ${occ && occ.occupied ? 'occupied' : 'empty'}">
                        ${occ && occ.occupied ? 'Belegt' : 'Leer'}
                    </span>
                </div>
                <div class="zone-item-info">
                    X: ${zone.x_min}..${zone.x_max}mm<br>
                    Y: ${zone.y_min}..${zone.y_max}mm
                </div>
            `;
            
            item.addEventListener('click', () => this.selectZone(zone));
            list.appendChild(item);
        });
    }
    
    selectZone(zone) {
        this.selectedZone = zone;
        this.renderZoneList();
        this.draw();
        this.openEditor(zone);
    }
    
    updateStatistics() {
        const total = this.zones.length;
        const enabled = this.zones.filter(z => z.enabled).length;
        const occupied = Object.values(this.occupancy).filter(o => o.occupied).length;
        
        document.getElementById('statTotal').textContent = total;
        document.getElementById('statEnabled').textContent = enabled;
        document.getElementById('statOccupied').textContent = occupied;
    }
    
    updateTargetInfo() {
        document.getElementById('targetInfo').textContent = 
            `Targets: ${this.targets.length}`;
    }
    
    // =========================================================================
    // ZONE EDITOR
    // =========================================================================
    
    openEditor(zone = null) {
        const editor = document.getElementById('zoneEditor');
        const title = document.getElementById('editorTitle');
        const form = document.getElementById('zoneForm');
        const deleteBtn = document.getElementById('deleteZoneBtn');
        
        this.editingZone = zone;
        
        if (zone) {
            title.textContent = 'Zone bearbeiten';
            document.getElementById('zoneName').value = zone.name;
            document.getElementById('zoneXMin').value = zone.x_min;
            document.getElementById('zoneXMax').value = zone.x_max;
            document.getElementById('zoneYMin').value = zone.y_min;
            document.getElementById('zoneYMax').value = zone.y_max;
            document.getElementById('zoneEnabled').checked = zone.enabled;
            deleteBtn.style.display = 'inline-block';
        } else {
            title.textContent = 'Neue Zone';
            form.reset();
            document.getElementById('zoneXMin').value = -1000;
            document.getElementById('zoneXMax').value = 1000;
            document.getElementById('zoneYMin').value = 1000;
            document.getElementById('zoneYMax').value = 3000;
            deleteBtn.style.display = 'none';
        }
        
        this.updateZoneInfo();
        editor.style.display = 'flex';
    }
    
    closeEditor() {
        document.getElementById('zoneEditor').style.display = 'none';
        this.editingZone = null;
        this.selectedZone = null;
        this.renderZoneList();
        this.draw();
    }
    
    updateZoneInfo() {
        const xMin = parseInt(document.getElementById('zoneXMin').value) || 0;
        const xMax = parseInt(document.getElementById('zoneXMax').value) || 0;
        const yMin = parseInt(document.getElementById('zoneYMin').value) || 0;
        const yMax = parseInt(document.getElementById('zoneYMax').value) || 0;
        
        const width = Math.abs(xMax - xMin);
        const height = Math.abs(yMax - yMin);
        const area = width * height;
        
        document.getElementById('zoneWidth').textContent = width;
        document.getElementById('zoneHeight').textContent = height;
        document.getElementById('zoneArea').textContent = area.toLocaleString();
    }
    
    updateEditorFields(zone) {
        // Update editor fields if currently editing this zone
        if (this.editingZone && this.editingZone.id === zone.id) {
            document.getElementById('zoneXMin').value = zone.x_min;
            document.getElementById('zoneXMax').value = zone.x_max;
            document.getElementById('zoneYMin').value = zone.y_min;
            document.getElementById('zoneYMax').value = zone.y_max;
            this.updateZoneInfo();
        }
    }
    
    // =========================================================================
    // CANVAS DRAWING
    // =========================================================================
    
    draw() {
        this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
        
        if (this.showGrid) {
            this.drawGrid();
        }
        
        this.drawAxes();
        this.drawZones();
        this.drawTargets();
        this.drawSensor();
    }
    
    drawGrid() {
        this.ctx.strokeStyle = '#e0e0e0';
        this.ctx.lineWidth = 1;
        
        // Vertical lines
        for (let x = -4000; x <= 4000; x += this.gridSize) {
            const px = this.mmToPixelX(x);
            this.ctx.beginPath();
            this.ctx.moveTo(px, 0);
            this.ctx.lineTo(px, this.canvas.height);
            this.ctx.stroke();
        }
        
        // Horizontal lines
        for (let y = 0; y <= 6000; y += this.gridSize) {
            const py = this.mmToPixelY(y);
            this.ctx.beginPath();
            this.ctx.moveTo(0, py);
            this.ctx.lineTo(this.canvas.width, py);
            this.ctx.stroke();
        }
    }
    
    drawAxes() {
        this.ctx.strokeStyle = '#999';
        this.ctx.lineWidth = 2;
        
        // Y-axis (vertical)
        const centerX = this.mmToPixelX(0);
        this.ctx.beginPath();
        this.ctx.moveTo(centerX, 0);
        this.ctx.lineTo(centerX, this.canvas.height);
        this.ctx.stroke();
        
        // X-axis (horizontal) - at sensor position
        const sensorY = this.mmToPixelY(0);
        this.ctx.beginPath();
        this.ctx.moveTo(0, sensorY);
        this.ctx.lineTo(this.canvas.width, sensorY);
        this.ctx.stroke();
    }
    
    drawSensor() {
        const x = this.mmToPixelX(0);
        const y = this.mmToPixelY(0);
        
        // Sensor als Dreieck
        this.ctx.fillStyle = '#e74c3c';
        this.ctx.beginPath();
        this.ctx.moveTo(x, y);
        this.ctx.lineTo(x - 10, y + 15);
        this.ctx.lineTo(x + 10, y + 15);
        this.ctx.closePath();
        this.ctx.fill();
        
        // Label
        this.ctx.fillStyle = '#333';
        this.ctx.font = '12px sans-serif';
        this.ctx.textAlign = 'center';
        this.ctx.fillText('Sensor', x, y + 30);
    }
    
    drawZones() {
        this.zones.forEach(zone => {
            if (!zone.enabled && zone !== this.selectedZone) return;
            
            const x1 = this.mmToPixelX(zone.x_min);
            const y1 = this.mmToPixelY(zone.y_min);
            const x2 = this.mmToPixelX(zone.x_max);
            const y2 = this.mmToPixelY(zone.y_max);
            
            const occ = this.occupancy[zone.id];
            const isOccupied = occ && occ.occupied;
            const isSelected = this.selectedZone && this.selectedZone.id === zone.id;
            
            // Fill
            this.ctx.fillStyle = isOccupied ? 
                'rgba(46, 204, 113, 0.2)' : 
                'rgba(52, 152, 219, 0.1)';
            this.ctx.fillRect(x1, y1, x2 - x1, y2 - y1);
            
            // Border
            this.ctx.strokeStyle = isSelected ? 
                '#e74c3c' : 
                (isOccupied ? '#2ecc71' : '#3498db');
            this.ctx.lineWidth = isSelected ? 3 : 2;
            this.ctx.strokeRect(x1, y1, x2 - x1, y2 - y1);
            
            // Label
            this.ctx.fillStyle = '#333';
            this.ctx.font = 'bold 14px sans-serif';
            this.ctx.textAlign = 'center';
            this.ctx.fillText(zone.name, (x1 + x2) / 2, y1 - 5);
            
            // Resize handles if selected
            if (isSelected) {
                this.drawResizeHandles(x1, y1, x2, y2);
            }
        });
    }
    
    drawResizeHandles(x1, y1, x2, y2) {
        const hs = this.handleSize;
        const midX = (x1 + x2) / 2;
        const midY = (y1 + y2) / 2;
        
        // Determine fill color based on hover state
        const getHandleColor = (handleType) => {
            return this.hoverHandle === handleType ? '#c0392b' : '#e74c3c';
        };
        
        // Corner handles
        this.ctx.fillStyle = getHandleColor('tl');
        this.ctx.fillRect(x1 - hs/2, y1 - hs/2, hs, hs);
        
        this.ctx.fillStyle = getHandleColor('tr');
        this.ctx.fillRect(x2 - hs/2, y1 - hs/2, hs, hs);
        
        this.ctx.fillStyle = getHandleColor('bl');
        this.ctx.fillRect(x1 - hs/2, y2 - hs/2, hs, hs);
        
        this.ctx.fillStyle = getHandleColor('br');
        this.ctx.fillRect(x2 - hs/2, y2 - hs/2, hs, hs);
        
        // Side handles
        this.ctx.fillStyle = getHandleColor('t');
        this.ctx.fillRect(midX - hs/2, y1 - hs/2, hs, hs);
        
        this.ctx.fillStyle = getHandleColor('r');
        this.ctx.fillRect(x2 - hs/2, midY - hs/2, hs, hs);
        
        this.ctx.fillStyle = getHandleColor('b');
        this.ctx.fillRect(midX - hs/2, y2 - hs/2, hs, hs);
        
        this.ctx.fillStyle = getHandleColor('l');
        this.ctx.fillRect(x1 - hs/2, midY - hs/2, hs, hs);
        
        // Draw white outline for better visibility
        this.ctx.strokeStyle = 'white';
        this.ctx.lineWidth = 2;
        const handles = [
            [x1, y1], [x2, y1], [x1, y2], [x2, y2],
            [midX, y1], [x2, midY], [midX, y2], [x1, midY]
        ];
        handles.forEach(([x, y]) => {
            this.ctx.strokeRect(x - hs/2, y - hs/2, hs, hs);
        });
    }
    
    drawTargets() {
        this.targets.forEach((target, idx) => {
            const x = this.mmToPixelX(target.x);
            const y = this.mmToPixelY(target.y);
            
            // Outer circle
            this.ctx.fillStyle = '#3498db';
            this.ctx.beginPath();
            this.ctx.arc(x, y, 8, 0, Math.PI * 2);
            this.ctx.fill();
            
            // Inner circle
            this.ctx.fillStyle = 'white';
            this.ctx.beginPath();
            this.ctx.arc(x, y, 4, 0, Math.PI * 2);
            this.ctx.fill();
            
            // Label
            this.ctx.fillStyle = '#333';
            this.ctx.font = '12px sans-serif';
            this.ctx.textAlign = 'center';
            this.ctx.fillText(`T${idx}`, x, y - 12);
        });
    }
    
    // =========================================================================
    // COORDINATE CONVERSION
    // =========================================================================
    
    mmToPixelX(mm) {
        return this.offsetX + mm * this.scale;
    }
    
    mmToPixelY(mm) {
        return this.offsetY - mm * this.scale;
    }
    
    pixelToMmX(px) {
        return (px - this.offsetX) / this.scale;
    }
    
    pixelToMmY(py) {
        return (this.offsetY - py) / this.scale;
    }
    
    snapToGridValue(value) {
        if (!this.snapToGrid) return Math.round(value);
        return Math.round(value / this.gridSize) * this.gridSize;
    }
    
    // =========================================================================
    // DRAG & DROP HELPERS
    // =========================================================================
    
    getHandleAtPosition(zone, px, py) {
        const x1 = this.mmToPixelX(zone.x_min);
        const y1 = this.mmToPixelY(zone.y_min);
        const x2 = this.mmToPixelX(zone.x_max);
        const y2 = this.mmToPixelY(zone.y_max);
        const midX = (x1 + x2) / 2;
        const midY = (y1 + y2) / 2;
        const hs = this.handleSize;
        
        // Check all handles (corners first, then sides)
        const handles = [
            { type: 'tl', x: x1, y: y1, cursor: 'nwse-resize' },
            { type: 'tr', x: x2, y: y1, cursor: 'nesw-resize' },
            { type: 'bl', x: x1, y: y2, cursor: 'nesw-resize' },
            { type: 'br', x: x2, y: y2, cursor: 'nwse-resize' },
            { type: 't', x: midX, y: y1, cursor: 'ns-resize' },
            { type: 'r', x: x2, y: midY, cursor: 'ew-resize' },
            { type: 'b', x: midX, y: y2, cursor: 'ns-resize' },
            { type: 'l', x: x1, y: midY, cursor: 'ew-resize' }
        ];
        
        for (const handle of handles) {
            if (Math.abs(px - handle.x) <= hs/2 && Math.abs(py - handle.y) <= hs/2) {
                return handle;
            }
        }
        
        return null;
    }
    
    isPointInZone(zone, px, py) {
        const x1 = this.mmToPixelX(zone.x_min);
        const y1 = this.mmToPixelY(zone.y_min);
        const x2 = this.mmToPixelX(zone.x_max);
        const y2 = this.mmToPixelY(zone.y_max);
        
        return px >= x1 && px <= x2 && py >= y1 && py <= y2;
    }
    
    getCursorForPosition(zone, px, py) {
        if (!this.selectedZone || this.selectedZone.id !== zone.id) {
            return 'pointer';
        }
        
        const handle = this.getHandleAtPosition(zone, px, py);
        if (handle) {
            return handle.cursor;
        }
        
        if (this.isPointInZone(zone, px, py)) {
            return 'move';
        }
        
        return 'default';
    }
    
    updateCursor(px, py) {
        let cursor = 'crosshair';
        
        // Check if hovering over selected zone
        if (this.selectedZone) {
            const zoneCursor = this.getCursorForPosition(this.selectedZone, px, py);
            if (zoneCursor !== 'default') {
                cursor = zoneCursor;
            }
        }
        
        this.canvas.style.cursor = cursor;
    }
    
    // =========================================================================
    // EVENT HANDLERS
    // =========================================================================
    
    setupEventListeners() {
        // Add Zone button
        document.getElementById('addZoneBtn').addEventListener('click', () => {
            this.openEditor();
        });
        
        // Close editor
        document.getElementById('closeEditor').addEventListener('click', () => {
            this.closeEditor();
        });
        
        // Cancel edit
        document.getElementById('cancelEditBtn').addEventListener('click', () => {
            this.closeEditor();
        });
        
        // Delete zone
        document.getElementById('deleteZoneBtn').addEventListener('click', () => {
            if (this.editingZone) {
                this.deleteZone(this.editingZone.id);
            }
        });
        
        // Form submit
        document.getElementById('zoneForm').addEventListener('submit', async (e) => {
            e.preventDefault();
            const formData = new FormData(e.target);
            
            const zoneData = {
                name: formData.get('name'),
                x_min: parseInt(formData.get('x_min')),
                x_max: parseInt(formData.get('x_max')),
                y_min: parseInt(formData.get('y_min')),
                y_max: parseInt(formData.get('y_max')),
                enabled: document.getElementById('zoneEnabled').checked
            };
            
            if (this.editingZone) {
                zoneData.id = this.editingZone.id;
            }
            
            const success = await this.saveZone(zoneData);
            if (success) {
                this.closeEditor();
            }
        });
        
        // Form inputs - update info
        ['zoneXMin', 'zoneXMax', 'zoneYMin', 'zoneYMax'].forEach(id => {
            document.getElementById(id).addEventListener('input', () => {
                this.updateZoneInfo();
            });
        });
        
        // Canvas settings
        document.getElementById('showGrid').addEventListener('change', (e) => {
            this.showGrid = e.target.checked;
            this.draw();
        });
        
        document.getElementById('snapToGrid').addEventListener('change', (e) => {
            this.snapToGrid = e.target.checked;
        });
        
        // Canvas mouse events
        this.canvas.addEventListener('mousemove', (e) => this.handleCanvasMouseMove(e));
        this.canvas.addEventListener('mousedown', (e) => this.handleCanvasMouseDown(e));
        this.canvas.addEventListener('mouseup', (e) => this.handleCanvasMouseUp(e));
        this.canvas.addEventListener('mouseleave', (e) => this.handleCanvasMouseLeave(e));
        this.canvas.addEventListener('dblclick', (e) => this.handleCanvasDoubleClick(e));
    }
    
    handleCanvasMouseMove(e) {
        const rect = this.canvas.getBoundingClientRect();
        const px = e.clientX - rect.left;
        const py = e.clientY - rect.top;
        const mmX = Math.round(this.pixelToMmX(px));
        const mmY = Math.round(this.pixelToMmY(py));
        
        document.getElementById('cursorPos').textContent = `X: ${mmX}mm, Y: ${mmY}mm`;
        
        // Handle dragging
        if (this.draggingZone && this.dragMode) {
            const deltaPxX = px - this.dragStart.x;
            const deltaPxY = py - this.dragStart.y;
            const deltaMmX = deltaPxX / this.scale;
            const deltaMmY = -deltaPxY / this.scale; // Invert Y
            
            // Get original zone values
            const origZone = this.zoneBeforeDrag;
            let newZone = { ...this.draggingZone };
            
            if (this.dragMode === 'move') {
                // Move entire zone
                newZone.x_min = this.snapToGridValue(origZone.x_min + deltaMmX);
                newZone.x_max = this.snapToGridValue(origZone.x_max + deltaMmX);
                newZone.y_min = this.snapToGridValue(origZone.y_min + deltaMmY);
                newZone.y_max = this.snapToGridValue(origZone.y_max + deltaMmY);
            } else {
                // Resize zone
                newZone.x_min = origZone.x_min;
                newZone.x_max = origZone.x_max;
                newZone.y_min = origZone.y_min;
                newZone.y_max = origZone.y_max;
                
                if (this.dragMode.includes('l')) {
                    newZone.x_min = this.snapToGridValue(origZone.x_min + deltaMmX);
                }
                if (this.dragMode.includes('r')) {
                    newZone.x_max = this.snapToGridValue(origZone.x_max + deltaMmX);
                }
                if (this.dragMode.includes('t')) {
                    newZone.y_min = this.snapToGridValue(origZone.y_min + deltaMmY);
                }
                if (this.dragMode.includes('b')) {
                    newZone.y_max = this.snapToGridValue(origZone.y_max + deltaMmY);
                }
            }
            
            // Ensure min < max
            if (newZone.x_min > newZone.x_max) {
                [newZone.x_min, newZone.x_max] = [newZone.x_max, newZone.x_min];
            }
            if (newZone.y_min > newZone.y_max) {
                [newZone.y_min, newZone.y_max] = [newZone.y_max, newZone.y_min];
            }
            
            // Update zone in array
            const zoneIndex = this.zones.findIndex(z => z.id === this.draggingZone.id);
            if (zoneIndex >= 0) {
                this.zones[zoneIndex] = newZone;
                this.draggingZone = newZone;
                this.selectedZone = newZone;
            }
            
            // Update editor fields in real-time
            this.updateEditorFields(newZone);
            
            this.draw();
            return;
        }
        
        // Update cursor and hover state
        this.hoverHandle = null;
        if (this.selectedZone) {
            const handle = this.getHandleAtPosition(this.selectedZone, px, py);
            if (handle) {
                this.hoverHandle = handle.type;
            }
        }
        
        this.updateCursor(px, py);
        
        // Redraw if hover changed
        if (this.hoverHandle) {
            this.draw();
        }
    }
    
    handleCanvasMouseDown(e) {
        const rect = this.canvas.getBoundingClientRect();
        const px = e.clientX - rect.left;
        const py = e.clientY - rect.top;
        
        // Check if clicking on selected zone's handle
        if (this.selectedZone) {
            const handle = this.getHandleAtPosition(this.selectedZone, px, py);
            if (handle) {
                // Start resize
                this.draggingZone = { ...this.selectedZone };
                this.zoneBeforeDrag = { ...this.selectedZone };
                this.dragMode = handle.type;
                this.dragStart = { x: px, y: py };
                return;
            }
            
            // Check if clicking inside selected zone
            if (this.isPointInZone(this.selectedZone, px, py)) {
                // Start move
                this.draggingZone = { ...this.selectedZone };
                this.zoneBeforeDrag = { ...this.selectedZone };
                this.dragMode = 'move';
                this.dragStart = { x: px, y: py };
                return;
            }
        }
        
        // Check if clicking on a zone
        for (const zone of this.zones) {
            if (this.isPointInZone(zone, px, py)) {
                this.selectZone(zone);
                return;
            }
        }
        
        // Clicked on empty space - deselect
        if (this.selectedZone) {
            this.selectedZone = null;
            this.renderZoneList();
            this.draw();
        }
    }
    
    async handleCanvasMouseUp(e) {
        if (this.draggingZone && this.dragMode) {
            // Save zone after drag
            const draggedZoneId = this.draggingZone.id;
            const success = await this.saveZone(this.draggingZone);
            
            if (success) {
                // Update was successful
                // loadZones() was already called by saveZone(), references are updated
                console.log('Zone updated successfully');
            } else {
                // Revert to original
                const zoneIndex = this.zones.findIndex(z => z.id === draggedZoneId);
                if (zoneIndex >= 0) {
                    this.zones[zoneIndex] = this.zoneBeforeDrag;
                    this.selectedZone = this.zoneBeforeDrag;
                    this.editingZone = this.zoneBeforeDrag;
                    this.updateEditorFields(this.zoneBeforeDrag);
                }
                alert('Fehler beim Speichern der Zone');
            }
            
            // Reset drag state
            this.draggingZone = null;
            this.dragMode = null;
            this.zoneBeforeDrag = null;
            this.draw();
        }
    }
    
    handleCanvasMouseLeave(e) {
        // Cancel drag if mouse leaves canvas
        if (this.draggingZone && this.zoneBeforeDrag) {
            const zoneIndex = this.zones.findIndex(z => z.id === this.draggingZone.id);
            if (zoneIndex >= 0) {
                this.zones[zoneIndex] = this.zoneBeforeDrag;
                this.selectedZone = this.zoneBeforeDrag;
                this.editingZone = this.zoneBeforeDrag;
                this.updateEditorFields(this.zoneBeforeDrag);
            }
        }
        
        this.draggingZone = null;
        this.dragMode = null;
        this.zoneBeforeDrag = null;
        this.hoverHandle = null;
        this.canvas.style.cursor = 'crosshair';
        this.draw();
    }
    
    handleCanvasDoubleClick(e) {
        const rect = this.canvas.getBoundingClientRect();
        const px = e.clientX - rect.left;
        const py = e.clientY - rect.top;
        const mmX = this.snapToGridValue(this.pixelToMmX(px));
        const mmY = this.snapToGridValue(this.pixelToMmY(py));
        
        // Create new zone at click position
        this.openEditor();
        document.getElementById('zoneName').value = `Zone ${this.zones.length + 1}`;
        document.getElementById('zoneXMin').value = mmX - 500;
        document.getElementById('zoneXMax').value = mmX + 500;
        document.getElementById('zoneYMin').value = Math.max(0, mmY - 500);
        document.getElementById('zoneYMax').value = mmY + 500;
        this.updateZoneInfo();
    }
}

// Initialize app when DOM is ready
document.addEventListener('DOMContentLoaded', () => {
    window.app = new ZoneManagementApp();
});
