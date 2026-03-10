"""
Konfigurations-Manager

Verwaltet das Laden und Speichern von Konfigurationen aus/in Dateien.
Unterstützt JSON und YAML Formate.
"""

import json
from pathlib import Path
from typing import Optional

from .models import MQTTConfig


class ConfigManager:
    """
    Verwaltet Konfigurationsdateien.
    
    Lädt und speichert Konfigurationen in JSON Format.
    Unterstützt MQTT-Konfiguration und weitere Settings.
    
    Config-Format (JSON):
    {
        "mqtt": {
            "broker_host": "localhost",
            "broker_port": 1883,
            "username": null,
            "password": null,
            "client_id": "hlk-ld2450",
            "base_topic": "sensors/hlk-2450",
            "qos": 0,
            "retain": false
        },
        "sensor": {
            "port": "/dev/ttyUSB0",
            "baudrate": 256000
        },
        "zones": {
            "database": "zones.db"
        },
        "web": {
            "host": "0.0.0.0",
            "port": 8000
        }
    }
    
    Example:
        config_mgr = ConfigManager('config.json')
        
        # Laden
        mqtt_config = config_mgr.load_mqtt_config()
        
        # Speichern
        config_mgr.save_mqtt_config(mqtt_config)
    """
    
    def __init__(self, config_path: str = "config.json"):
        """
        Initialisiert den Config Manager.
        
        Args:
            config_path: Pfad zur Konfigurationsdatei
        """
        self.config_path = Path(config_path)
        self._config: dict = {}
    
    def load(self) -> dict:
        """
        Lädt die komplette Konfiguration.
        
        Erstellt eine Default-Konfiguration falls Datei nicht existiert.
        
        Returns:
            dict: Die geladene Konfiguration
        """
        if self.config_path.exists():
            try:
                with open(self.config_path, 'r', encoding='utf-8') as f:
                    self._config = json.load(f)
            except Exception as e:
                print(f"Error loading config: {e}")
                self._config = self._get_default_config()
        else:
            # Default-Config erstellen
            self._config = self._get_default_config()
            self.save()
        
        return self._config
    
    def save(self):
        """
        Speichert die aktuelle Konfiguration.
        """
        try:
            with open(self.config_path, 'w', encoding='utf-8') as f:
                json.dump(self._config, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"Error saving config: {e}")
    
    def _get_default_config(self) -> dict:
        """
        Gibt eine Default-Konfiguration zurück.
        
        Returns:
            dict: Default-Konfiguration
        """
        return {
            'mqtt': {
                'broker_host': 'localhost',
                'broker_port': 1883,
                'username': None,
                'password': None,
                'client_id': 'hlk-ld2450',
                'base_topic': 'sensors/hlk-2450',
                'qos': 0,
                'retain': False
            },
            'sensor': {
                'port': '/dev/ttyUSB0',
                'baudrate': 256000
            },
            'zones': {
                'database': 'zones.db'
            },
            'web': {
                'host': '0.0.0.0',
                'port': 8000
            },
            'publishing': {
                'target_update_interval': 0.5  # 500ms
            }
        }
    
    # =========================================================================
    # MQTT CONFIGURATION
    # =========================================================================
    
    def load_mqtt_config(self) -> MQTTConfig:
        """
        Lädt die MQTT-Konfiguration.
        
        Returns:
            MQTTConfig: Die MQTT-Konfiguration
        """
        if not self._config:
            self.load()
        
        mqtt_dict = self._config.get('mqtt', {})
        return MQTTConfig.from_dict(mqtt_dict)
    
    def save_mqtt_config(self, mqtt_config: MQTTConfig):
        """
        Speichert die MQTT-Konfiguration.
        
        Args:
            mqtt_config: Die zu speichernde MQTT-Konfiguration
        """
        if not self._config:
            self.load()
        
        self._config['mqtt'] = mqtt_config.to_dict()
        self.save()
    
    # =========================================================================
    # SENSOR CONFIGURATION
    # =========================================================================
    
    def get_sensor_port(self) -> str:
        """Gibt den Sensor-Port zurück"""
        if not self._config:
            self.load()
        return self._config.get('sensor', {}).get('port', '/dev/ttyUSB0')
    
    def get_sensor_baudrate(self) -> int:
        """Gibt die Sensor-Baudrate zurück"""
        if not self._config:
            self.load()
        return self._config.get('sensor', {}).get('baudrate', 256000)
    
    def set_sensor_config(self, port: str, baudrate: int):
        """
        Setzt die Sensor-Konfiguration.
        
        Args:
            port: Serieller Port
            baudrate: Baudrate
        """
        if not self._config:
            self.load()
        
        if 'sensor' not in self._config:
            self._config['sensor'] = {}
        
        self._config['sensor']['port'] = port
        self._config['sensor']['baudrate'] = baudrate
        self.save()
    
    # =========================================================================
    # ZONES CONFIGURATION
    # =========================================================================
    
    def get_zones_database(self) -> str:
        """Gibt den Pfad zur Zonen-Datenbank zurück"""
        if not self._config:
            self.load()
        return self._config.get('zones', {}).get('database', 'zones.db')
    
    # =========================================================================
    # WEB CONFIGURATION
    # =========================================================================
    
    def get_web_host(self) -> str:
        """Gibt den Web-Server Host zurück"""
        if not self._config:
            self.load()
        return self._config.get('web', {}).get('host', '0.0.0.0')
    
    def get_web_port(self) -> int:
        """Gibt den Web-Server Port zurück"""
        if not self._config:
            self.load()
        return self._config.get('web', {}).get('port', 8000)
    
    # =========================================================================
    # PUBLISHING CONFIGURATION
    # =========================================================================
    
    def get_target_update_interval(self) -> float:
        """Gibt das Target-Update-Interval in Sekunden zurück"""
        if not self._config:
            self.load()
        return self._config.get('publishing', {}).get('target_update_interval', 0.5)
