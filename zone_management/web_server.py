"""
FastAPI Web-Server für Zone Management

Stellt REST API Endpoints und WebSocket für Echtzeit-Updates bereit.
"""

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse
from typing import List, Dict
import asyncio
import json
from pathlib import Path

from .models import Zone, ZoneOccupancy
from .zone_manager import ZoneManager
from ld2450_async.models import TargetData


class WebServer:
    """
    FastAPI Web-Server für Zone-Management.
    
    Stellt bereit:
    - REST API für Zonen CRUD
    - WebSocket für Echtzeit Target/Zone Updates
    - Static File Serving für Frontend
    
    REST Endpoints:
        GET    /api/zones          - Alle Zonen
        GET    /api/zones/{id}     - Eine Zone
        POST   /api/zones          - Zone erstellen
        PUT    /api/zones/{id}     - Zone aktualisieren
        DELETE /api/zones/{id}     - Zone löschen
        GET    /api/targets        - Aktuelle Targets
        GET    /api/occupancy      - Alle Occupancy-Status
        GET    /api/occupancy/{id} - Occupancy einer Zone
        GET    /api/statistics     - Statistiken
    
    WebSocket:
        /ws - Echtzeit-Updates für Targets und Occupancy
    
    Example:
        zone_manager = ZoneManager(database)
        server = WebServer(zone_manager)
        
        # In separatem Task:
        await server.run(host="0.0.0.0", port=8000)
    """
    
    def __init__(self, zone_manager: ZoneManager):
        """
        Initialisiert den Web-Server.
        
        Args:
            zone_manager: Zone Manager Instanz
        """
        self.zone_manager = zone_manager
        self.app = FastAPI(title="HLK-LD2450 Zone Management")
        
        # WebSocket Connections
        self.ws_clients: List[WebSocket] = []
        
        # Aktuelle Daten (für API)
        self.current_targets: List[TargetData] = []
        
        # Routes registrieren
        self._setup_routes()
    
    def _setup_routes(self):
        """Registriert alle API Routes"""
        
        # =====================================================================
        # STATIC FILES & FRONTEND
        # =====================================================================
        
        @self.app.get("/", response_class=HTMLResponse)
        async def index():
            """Serving the main HTML page"""
            html_path = Path(__file__).parent.parent / "static" / "index.html"
            if html_path.exists():
                return FileResponse(html_path)
            return HTMLResponse("<h1>Zone Management</h1><p>Frontend not found. Please create static/index.html</p>")
        
        # Static files (CSS, JS)
        static_path = Path(__file__).parent.parent / "static"
        if static_path.exists():
            self.app.mount("/static", StaticFiles(directory=str(static_path)), name="static")
        
        # =====================================================================
        # ZONES API
        # =====================================================================
        
        @self.app.get("/api/zones")
        async def get_zones() -> List[Dict]:
            """Alle Zonen abrufen"""
            zones = await self.zone_manager.get_all_zones()
            return [zone.to_dict() for zone in zones]
        
        @self.app.get("/api/zones/{zone_id}")
        async def get_zone(zone_id: int) -> Dict:
            """Eine Zone abrufen"""
            zone = await self.zone_manager.get_zone(zone_id)
            if not zone:
                raise HTTPException(status_code=404, detail="Zone not found")
            return zone.to_dict()
        
        @self.app.post("/api/zones")
        async def create_zone(zone_data: Dict) -> Dict:
            """Zone erstellen"""
            # ID auto-generieren wenn nicht angegeben
            if 'id' not in zone_data:
                # Nächste verfügbare ID ermitteln
                zones = await self.zone_manager.get_all_zones()
                if zones:
                    zone_data['id'] = max(z.id for z in zones) + 1
                else:
                    zone_data['id'] = 1
            
            zone = Zone.from_dict(zone_data)
            success = await self.zone_manager.add_zone(zone)
            
            if not success:
                raise HTTPException(status_code=500, detail="Failed to create zone")
            
            return zone.to_dict()
        
        @self.app.put("/api/zones/{zone_id}")
        async def update_zone(zone_id: int, zone_data: Dict) -> Dict:
            """Zone aktualisieren"""
            zone_data['id'] = zone_id  # ID überschreiben
            zone = Zone.from_dict(zone_data)
            success = await self.zone_manager.update_zone(zone)
            
            if not success:
                raise HTTPException(status_code=500, detail="Failed to update zone")
            
            return zone.to_dict()
        
        @self.app.delete("/api/zones/{zone_id}")
        async def delete_zone(zone_id: int) -> Dict:
            """Zone löschen"""
            success = await self.zone_manager.delete_zone(zone_id)
            
            if not success:
                raise HTTPException(status_code=404, detail="Zone not found")
            
            return {"success": True}
        
        # =====================================================================
        # TARGETS API
        # =====================================================================
        
        @self.app.get("/api/targets")
        async def get_targets() -> List[Dict]:
            """Aktuelle Targets abrufen"""
            targets_data = []
            for idx, target in enumerate(self.current_targets):
                if target.is_valid:
                    targets_data.append({
                        'id': idx,
                        'x': target.x,
                        'y': target.y,
                        'speed': target.speed,
                        'distance': round(target.distance, 2),
                        'angle': round(target.angle, 2)
                    })
            return targets_data
        
        # =====================================================================
        # OCCUPANCY API
        # =====================================================================
        
        @self.app.get("/api/occupancy")
        async def get_all_occupancy() -> Dict[int, Dict]:
            """Alle Occupancy-Status abrufen"""
            occupancy_dict = self.zone_manager.get_all_occupancy()
            return {
                zone_id: occ.to_dict() 
                for zone_id, occ in occupancy_dict.items()
            }
        
        @self.app.get("/api/occupancy/{zone_id}")
        async def get_occupancy(zone_id: int) -> Dict:
            """Occupancy einer Zone abrufen"""
            occupancy = self.zone_manager.get_occupancy(zone_id)
            if not occupancy:
                raise HTTPException(status_code=404, detail="Zone not found")
            return occupancy.to_dict()
        
        # =====================================================================
        # STATISTICS API
        # =====================================================================
        
        @self.app.get("/api/statistics")
        async def get_statistics() -> Dict:
            """Statistiken abrufen"""
            return self.zone_manager.get_statistics()
        
        # =====================================================================
        # WEBSOCKET
        # =====================================================================
        
        @self.app.websocket("/ws")
        async def websocket_endpoint(websocket: WebSocket):
            """WebSocket für Echtzeit-Updates"""
            await websocket.accept()
            self.ws_clients.append(websocket)
            
            try:
                # Initial state senden
                await self._send_ws_update(websocket)
                
                # Auf Nachrichten warten (Keep-Alive)
                while True:
                    data = await websocket.receive_text()
                    # Hier könnten Commands verarbeitet werden
                    
            except WebSocketDisconnect:
                self.ws_clients.remove(websocket)
    
    # =========================================================================
    # TARGET UPDATES
    # =========================================================================
    
    def update_targets(self, targets: List[TargetData]):
        """
        Aktualisiert die aktuellen Targets (non-blocking).
        
        Args:
            targets: Die aktuellen Targets
        """
        self.current_targets = targets
        
        # WebSocket Update senden (non-blocking)
        asyncio.create_task(self._broadcast_targets())
    
    async def _broadcast_targets(self):
        """Sendet Target-Update an alle WebSocket Clients"""
        if not self.ws_clients:
            return
        
        targets_data = []
        for idx, target in enumerate(self.current_targets):
            if target.is_valid:
                targets_data.append({
                    'id': idx,
                    'x': target.x,
                    'y': target.y,
                    'speed': target.speed,
                    'distance': round(target.distance, 2),
                    'angle': round(target.angle, 2)
                })
        
        message = json.dumps({
            'type': 'targets',
            'data': targets_data
        })
        
        # An alle Clients senden
        disconnected = []
        for client in self.ws_clients:
            try:
                await client.send_text(message)
            except:
                disconnected.append(client)
        
        # Disconnected clients entfernen
        for client in disconnected:
            self.ws_clients.remove(client)
    
    async def broadcast_occupancy(self, occupancy: ZoneOccupancy):
        """
        Sendet Occupancy-Update an alle WebSocket Clients.
        
        Args:
            occupancy: Der geänderte Occupancy-Status
        """
        if not self.ws_clients:
            return
        
        message = json.dumps({
            'type': 'occupancy',
            'data': occupancy.to_dict()
        })
        
        disconnected = []
        for client in self.ws_clients:
            try:
                await client.send_text(message)
            except:
                disconnected.append(client)
        
        for client in disconnected:
            self.ws_clients.remove(client)
    
    async def _send_ws_update(self, websocket: WebSocket):
        """Sendet vollständiges Update an einen Client"""
        # Zones
        zones = await self.zone_manager.get_all_zones()
        await websocket.send_text(json.dumps({
            'type': 'zones',
            'data': [zone.to_dict() for zone in zones]
        }))
        
        # Targets
        targets_data = []
        for idx, target in enumerate(self.current_targets):
            if target.is_valid:
                targets_data.append({
                    'id': idx,
                    'x': target.x,
                    'y': target.y,
                    'speed': target.speed
                })
        
        await websocket.send_text(json.dumps({
            'type': 'targets',
            'data': targets_data
        }))
        
        # Occupancy
        occupancy = self.zone_manager.get_all_occupancy()
        await websocket.send_text(json.dumps({
            'type': 'occupancy',
            'data': {k: v.to_dict() for k, v in occupancy.items()}
        }))
