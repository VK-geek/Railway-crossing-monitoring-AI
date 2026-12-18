"""
Master Railway Crossing System Orchestrator
Coordinates Gate Detection (Fine-tuned YOLO), PTZ Camera Presets, Train Tracking, and Alert Dispatching.
"""

import os
import time
import cv2
import numpy as np
from typing import Dict, Any, Optional

from gate_detector import GateDetector
from train_and_trespass_detector import TrainAndTrespassDetector
from ptz_controller import PTZController
from alert_engine import AlertEngine

class CrossingSystemController:
    STATE_GATE_OPEN = "GATE_OPEN"
    STATE_GATE_CLOSING = "GATE_CLOSING"
    STATE_GATE_CLOSED = "GATE_CLOSED"
    STATE_PTZ_PIVOTING = "PTZ_PIVOTING_TO_TRACK"
    STATE_TRACK_WATCH = "TRACK_WATCH_MODE"
    STATE_TRAIN_APPROACHING = "TRAIN_APPROACHING"
    STATE_EMERGENCY_TRESPASS = "EMERGENCY_TRESPASS"
    STATE_ALL_CLEAR = "ALL_CLEAR_RESETTING"

    def __init__(self, guard_phone: str = "+919876543210"):
        self.gate_detector = GateDetector(model_path="fine_tuned_gate_yolov8.pt", conf_threshold=0.15)
        self.train_detector = TrainAndTrespassDetector()
        self.ptz = PTZController(is_simulation=True)
        self.alert = AlertEngine(guard_phone=guard_phone)

        self.current_state = self.STATE_GATE_OPEN
        self.last_state_change = time.time()
        self.active_alert_message = ""
        self.events_log = []
        self.last_closed_gate_boxes = []
        self.last_closed_boom_angle = 4.0
        self.is_occlusion_locked = False
        self._frame_idx = 0
        self._last_gate_res = None
        self.gate_skip_interval = int(os.getenv("GATE_SKIP_INTERVAL", "4"))

        # Auto-load calibrated Crossing Zone ROI from roi_config.json
        import json
        if os.path.exists("roi_config.json"):
            try:
                with open("roi_config.json", "r") as f:
                    cfg = json.load(f)
                    if "crossing_zone_roi" in cfg and "polygon_normalized" in cfg["crossing_zone_roi"]:
                        self.train_detector.danger_roi = cfg["crossing_zone_roi"]["polygon_normalized"]
                        self.log_event("CONFIG_ROI", f"Loaded calibrated Crossing Zone ROI ({len(self.train_detector.danger_roi)} points)")
            except Exception as e:
                print(f"[WARN] Failed to load roi_config.json: {e}")

        self.log_event("SYSTEM_INIT", "System Initialized with Fine-Tuned YOLO Gate Model.")

    def set_danger_roi(self, roi: Optional[Any]):
        """Sets or clears the normalized Danger Zone ROI polygon / bounding box."""
        self.train_detector.danger_roi = roi
        if roi:
            self.log_event("CONFIG_ROI", f"Danger Zone ROI updated.")

    def log_event(self, event_type: str, message: str):
        record = {
            "time": time.strftime("%H:%M:%S"),
            "type": event_type,
            "message": message,
            "state": self.current_state
        }
        self.events_log.insert(0, record)
        if len(self.events_log) > 50:
            self.events_log.pop()

    def process_frame(self, frame: np.ndarray, source_mode: str = "auto", is_static_image: bool = False) -> Dict[str, Any]:
        h, w = frame.shape[:2]
        
        # 1. Run Pure Fine-Tuned YOLO Gate Detection (skip intermediate video frames for speed)
        run_gate = (
            is_static_image
            or self._last_gate_res is None
            or self.is_occlusion_locked
            or (self._frame_idx % self.gate_skip_interval == 0)
        )
        if run_gate:
            gate_res = self.gate_detector.process_frame(frame, is_static_image=is_static_image, draw=False)
            if not is_static_image:
                self._last_gate_res = gate_res
        else:
            gate_res = self._last_gate_res

        if not is_static_image:
            self._frame_idx += 1

        raw_gate_state = gate_res["state"]
        raw_boom_angle = gate_res["angle"]
        raw_gate_boxes = gate_res.get("gate_boxes", [])

        # Cache valid closed gate boxes & angles (strictly horizontal closed boxes, never vertical poles)
        genuine_closed_boxes = [b for b in raw_gate_boxes if b.get("state") == "CLOSED" and b.get("aspect", 0) > 1.2]
        if genuine_closed_boxes and not self.is_occlusion_locked:
            self.last_closed_gate_boxes = genuine_closed_boxes
            self.last_closed_boom_angle = genuine_closed_boxes[0].get("angle", 4.0)

        # 2. Prior context & preliminary shut status for train detector
        prior_gate_was_shut = (self.current_state in [
            self.STATE_GATE_CLOSED, self.STATE_PTZ_PIVOTING, 
            self.STATE_TRACK_WATCH, self.STATE_TRAIN_APPROACHING,
            self.STATE_EMERGENCY_TRESPASS
        ])
        preliminary_is_gate_shut = (raw_gate_state == "CLOSED") or prior_gate_was_shut

        # 3. Run Train & Pedestrian Trespass Detection
        train_res = self.train_detector.process_frame(frame, is_gate_closed=preliminary_is_gate_shut)
        train_detected = train_res["train_detected"]
        train_occupancy = train_res.get("train_occupancy_ratio", 0.0)
        train_approaching = train_res["train_approaching"]
        trespass_count = train_res["trespass_count"]

        # 4. Occlusion Edge Case Guard:
        # If a train is actively passing through the crossing (occupying >30% of the screen, or actively passing
        # after being tracked approaching), the camera's view of the barrier arm is occluded by the train body.
        # Under no circumstance can an entrance barrier lift while a locomotive traverses the tracks.
        # Lock the gate state to CLOSED and ignore new gate angle readings until the train completely clears.
        is_train_actively_passing = train_detected and (
            train_occupancy >= 0.30 or 
            self.is_occlusion_locked or 
            (prior_gate_was_shut and train_detected)
        )

        if is_train_actively_passing:
            if not self.is_occlusion_locked:
                self.is_occlusion_locked = True
                self.log_event("OCCLUSION_GUARD", f"Train actively passing (screen occupancy: {train_occupancy*100:.1f}%). Gate state locked to CLOSED.")
            
            gate_state = "CLOSED"
            boom_angle = self.last_closed_boom_angle
            is_gate_shut = True
            
            # Lock GateDetector's internal state & keep drawing the confirmed closed barrier (ignore occluded/spurious vertical detections)
            self.gate_detector.current_state = "CLOSED"
            self.gate_detector.confidence = 0.99
            gate_boxes_to_draw = self.last_closed_gate_boxes
        else:
            if self.is_occlusion_locked and not train_detected:
                self.is_occlusion_locked = False
                self.log_event("OCCLUSION_GUARD", "Train cleared crossing. Resuming active gate angle tracking.")

            gate_state = raw_gate_state
            boom_angle = raw_boom_angle
            gate_boxes_to_draw = raw_gate_boxes
            if gate_state == "CLOSED":
                is_gate_shut = True
            elif gate_state == "OPEN":
                is_gate_shut = False
            elif is_static_image:
                is_gate_shut = False
            else:
                is_gate_shut = prior_gate_was_shut and (gate_state != "OPEN")

        prev_state = self.current_state

        # 5. Finite State Machine Transitions
        if gate_state == "OPEN" and not is_train_actively_passing:
            self.current_state = self.STATE_GATE_OPEN
            self.active_alert_message = ""
            if prev_state != self.STATE_GATE_OPEN and prev_state != self.STATE_ALL_CLEAR:
                self.ptz.move_to_preset(PTZController.PRESET_GATE)

        elif self.current_state == self.STATE_GATE_OPEN:
            if gate_state in ["CLOSING", "CLOSED"]:
                self.current_state = self.STATE_GATE_CLOSING
                self.log_event("YOLO_GATE", f"Gate transition detected by YOLO: {gate_state}")

        elif self.current_state == self.STATE_GATE_CLOSING:
            if gate_state == "CLOSED":
                self.current_state = self.STATE_GATE_CLOSED
                self.log_event("YOLO_GATE", "Gate is fully CLOSED (horizontal bbox detected)")
                self.current_state = self.STATE_PTZ_PIVOTING
                self.ptz.move_to_preset(PTZController.PRESET_TRACK)
                self.log_event("PTZ_EVENT", "PTZ Camera pivoting to Preset 2 (Track Approach View)")
            elif gate_state == "OPEN":
                self.current_state = self.STATE_GATE_OPEN
                self.active_alert_message = ""

        elif self.current_state == self.STATE_PTZ_PIVOTING:
            self.current_state = self.STATE_TRACK_WATCH
            self.log_event("TRACK_EVENT", "Camera aligned with Track. Active AI scanning for trains...")

        elif self.current_state in [self.STATE_TRACK_WATCH, self.STATE_TRAIN_APPROACHING]:
            if trespass_count > 0 and (train_detected or self.current_state == self.STATE_TRAIN_APPROACHING):
                self.current_state = self.STATE_EMERGENCY_TRESPASS
                self.active_alert_message = f"CRITICAL: {trespass_count} Student(s) on tracks while train approaching!"
                self.log_event("CRITICAL_ALERT", self.active_alert_message)
                self.alert.trigger_siren(duration_sec=5)
                self.alert.dispatch_call_alert("CRITICAL_TRESPASSER", self.active_alert_message)

            elif train_detected and (train_approaching or is_train_actively_passing):
                self.current_state = self.STATE_TRAIN_APPROACHING
                self.active_alert_message = "Train approaching crossing at speed!"
                if prev_state != self.STATE_TRAIN_APPROACHING:
                    self.log_event("TRAIN_ALERT", self.active_alert_message)
                    self.alert.trigger_siren(duration_sec=3)
                    self.alert.dispatch_call_alert("TRAIN_APPROACHING", "Train incoming at Amrita crossing. Gate confirmed closed.")

            elif not train_detected and prev_state == self.STATE_TRAIN_APPROACHING:
                self.current_state = self.STATE_ALL_CLEAR
                self.log_event("TRAIN_EVENT", "Train has passed crossing. Resetting PTZ to Gate View.")
                self.ptz.move_to_preset(PTZController.PRESET_GATE)

        elif self.current_state == self.STATE_EMERGENCY_TRESPASS:
            if trespass_count == 0 and train_detected:
                # Student stepped out of danger zone -> Downgrade immediately to amber caution
                self.current_state = self.STATE_TRAIN_APPROACHING
                self.active_alert_message = "Train approaching crossing. Crossing zone clear."
                self.log_event("SAFETY_EVENT", "Student vacated danger zone. Alert downgraded to TRAIN_APPROACHING.")
            elif trespass_count == 0 and not train_detected:
                self.current_state = self.STATE_ALL_CLEAR
                self.log_event("SAFETY_EVENT", "Danger zone clear and train passed. Resetting system.")
                self.ptz.move_to_preset(PTZController.PRESET_GATE)

        elif self.current_state == self.STATE_ALL_CLEAR:
            if gate_state == "OPEN":
                self.current_state = self.STATE_GATE_OPEN
                self.active_alert_message = ""
                self.log_event("SYSTEM_EVENT", "Gate opened safely. System returned to IDLE_GATE_OPEN.")

        # Composite HUD: Overlay Gate Detector HUD on top of the Crossing Zone / Train annotated frame
        if "annotated_frame" in train_res and train_res["annotated_frame"] is not None:
            annotated = self.gate_detector.draw_annotations(train_res["annotated_frame"].copy(), gate_boxes_to_draw)
        else:
            annotated = gate_res["annotated_frame"]

        return {
            "system_state": self.current_state,
            "gate_state": gate_state,
            "boom_angle": boom_angle,
            "ptz_status": self.ptz.get_status(),
            "train_detected": train_detected,
            "train_approaching": train_approaching,
            "trespass_count": trespass_count,
            "alert_active": self.alert.siren_active,
            "alert_message": self.active_alert_message,
            "annotated_frame": annotated
        }
