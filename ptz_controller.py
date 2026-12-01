"""
PTZ (Pan-Tilt-Zoom) Camera Controller
Supports:
1. Simulated PTZ mode (for laptops & video file demonstrations)
2. Real ONVIF IP camera control (sends network PTZ preset commands)
"""

import time
from typing import Dict, Any, Optional

class PTZController:
    PRESET_GATE = "GATE_MONITOR"
    PRESET_TRACK = "TRACK_APPROACH"

    def __init__(self, ip: Optional[str] = None, port: int = 80, 
                 username: str = "admin", password: str = "admin", 
                 is_simulation: bool = True):
        self.is_simulation = is_simulation
        self.ip = ip
        self.port = port
        self.username = username
        self.password = password
        
        # Current simulated state
        self.current_preset = self.PRESET_GATE
        self.pan_angle = 0.0     # 0° = Gate, 75° = Track
        self.tilt_angle = -10.0  # -10° = Looking down at gate, 0° = Down the track
        self.zoom_level = 1.0    # 1.0x = Wide, 2.5x = Telephoto for track
        self.is_moving = False
        self.last_move_time = time.time()
        
        # Real ONVIF client placeholder
        self.onvif_client = None
        if not self.is_simulation and self.ip:
            self._connect_onvif()

    def _connect_onvif(self):
        try:
            from onvif import ONVIFCamera
            self.onvif_cam = ONVIFCamera(self.ip, self.port, self.username, self.password)
            self.ptz_service = self.onvif_cam.create_ptz_service()
            print(f"[PTZ] Successfully connected to ONVIF camera at {self.ip}:{self.port}")
        except Exception as e:
            print(f"[PTZ] Warning: Could not connect to ONVIF camera ({e}). Falling back to Simulation Mode.")
            self.is_simulation = True

    def move_to_preset(self, preset_name: str) -> bool:
        """
        Commands the PTZ camera to move to either:
        - PRESET_GATE (looks at the crossing barrier)
        - PRESET_TRACK (pivots toward oncoming train track)
        """
        if self.current_preset == preset_name and not self.is_moving:
            return True

        self.current_preset = preset_name
        self.is_moving = True
        self.last_move_time = time.time()
        
        target_pan = 75.0 if preset_name == self.PRESET_TRACK else 0.0
        target_tilt = 0.0 if preset_name == self.PRESET_TRACK else -10.0
        target_zoom = 2.2 if preset_name == self.PRESET_TRACK else 1.0

        if not self.is_simulation and self.onvif_client:
            try:
                # Real ONVIF preset call
                preset_token = "2" if preset_name == self.PRESET_TRACK else "1"
                self.ptz_service.GotoPreset({"ProfileToken": "Profile1", "PresetToken": preset_token})
            except Exception as e:
                print(f"[PTZ] ONVIF command failed: {e}")

        # Update simulated angles
        self.pan_angle = target_pan
        self.tilt_angle = target_tilt
        self.zoom_level = target_zoom
        self.is_moving = False
        return True

    def get_status(self) -> Dict[str, Any]:
        return {
            "current_preset": self.current_preset,
            "pan_deg": self.pan_angle,
            "tilt_deg": self.tilt_angle,
            "zoom": f"{self.zoom_level:.1f}x",
            "is_moving": self.is_moving,
            "mode": "Simulation" if self.is_simulation else "ONVIF IP Camera"
        }
