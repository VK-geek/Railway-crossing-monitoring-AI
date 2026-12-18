"""
Pure YOLOv8 Level-Crossing Gate Detector
Uses ONLY the fine-tuned YOLOv8 model trained on the Roboflow Indian Railway dataset.
Detects the exact bounding box of the gate and classifies:
- OPEN (Height > Width, upright vertical arm)
- CLOSED (Width >> Height, horizontal barrier blocking road)
- CLOSING / TRANSITION (Angled bounding box)
"""

import os
import cv2
import numpy as np
if not hasattr(np, "bool"):
    np.bool = bool
from ultralytics import YOLO
from typing import Dict, Any, List, Optional
from collections import deque

class GateDetector:
    def __init__(self, model_path: str = "fine_tuned_gate_yolov8.pt", conf_threshold: float = 0.15, buffer_size: int = 4, mode: str = "single_primary"):
        engine_path = os.path.splitext(model_path)[0] + ".engine"
        self.is_engine = os.path.exists(engine_path)
        self.engine_imgsz = int(os.getenv("TRT_IMGSZ", "416"))
        load_path = engine_path if self.is_engine else model_path
        print(f"[YOLO GATE DETECTOR] Loading fine-tuned model: {load_path} (Mode: {mode}, TRT: {self.is_engine})...")
        self.model = YOLO(load_path, task="detect") if self.is_engine else YOLO(load_path)
        self.conf_threshold = conf_threshold
        self.mode = mode  # "single_primary" (Recommended) or "all_gates"
        
        self.state_history = deque(maxlen=buffer_size)
        self.current_state = "UNKNOWN"
        self.confidence = 0.0
        self.last_boxes = []

    def _merge_overlapping_gates(self, boxes: List[Dict]) -> List[Dict]:
        """
        Merges redundant overlapping bounding boxes on the same gate arm
        while preserving distinct separate gates (e.g. Left Gate vs Right Gate).
        """
        if not boxes:
            return []
        
        # Sort boxes by X coordinate (left to right)
        sorted_b = sorted(boxes, key=lambda b: b['box'][0])
        merged = []
        
        for b in sorted_b:
            x1, y1, x2, y2 = b['box']
            w = x2 - x1
            h = y2 - y1
            matched = False
            for m in merged:
                mx1, my1, mx2, my2 = m['box']
                mw = mx2 - mx1
                mh = my2 - my1
                
                if b['state'] == 'CLOSED' and m['state'] == 'CLOSED':
                    # Vertical overlap check for horizontal barriers
                    inter_y1 = max(y1, my1)
                    inter_y2 = min(y2, my2)
                    inter_h = max(0, inter_y2 - inter_y1)
                    min_h = min(h, mh)
                    if inter_h / (min_h + 1e-5) > 0.30:
                        nx1, ny1 = min(x1, mx1), min(y1, my1)
                        nx2, ny2 = max(x2, mx2), max(y2, my2)
                        m['box'] = (nx1, ny1, nx2, ny2)
                        m['conf'] = max(m['conf'], b['conf'])
                        nw = nx2 - nx1
                        nh = ny2 - ny1
                        m['aspect'] = nw / (nh + 1e-5)
                        matched = True
                        break
                else:
                    # Horizontal overlap check for upright open gates
                    inter_x1 = max(x1, mx1)
                    inter_x2 = min(x2, mx2)
                    inter_w = max(0, inter_x2 - inter_x1)
                    min_w = min(w, mw)
                    if inter_w / (min_w + 1e-5) > 0.35 and b['state'] == m['state']:
                        nx1, ny1 = min(x1, mx1), min(y1, my1)
                        nx2, ny2 = max(x2, mx2), max(y2, my2)
                        m['box'] = (nx1, ny1, nx2, ny2)
                        m['conf'] = max(m['conf'], b['conf'])
                        nw = nx2 - nx1
                        nh = ny2 - ny1
                        m['aspect'] = nw / (nh + 1e-5)
                        matched = True
                        break
            if not matched:
                merged.append(b.copy())
        return merged

    def _select_primary_gate(self, gates: List[Dict]) -> List[Dict]:
        """
        Selects the single most dominant, highest-confidence primary reference gate.
        Eliminates multi-gate overlap, clutter, and conflicting detections.
        """
        if not gates:
            return []

        # 1. Safety Priority: If any gate is CLOSED, the road is blocked!
        closed_gates = [g for g in gates if g["state"] == "CLOSED"]
        if closed_gates:
            min_x = min(g["box"][0] for g in closed_gates)
            min_y = min(g["box"][1] for g in closed_gates)
            max_x = max(g["box"][2] for g in closed_gates)
            max_y = max(g["box"][3] for g in closed_gates)
            best_conf = max(g["conf"] for g in closed_gates)
            w = max_x - min_x
            h = max_y - min_y
            return [{
                "box": (min_x, min_y, max_x, max_y),
                "conf": best_conf,
                "aspect": w / (h + 1e-5),
                "state": "CLOSED",
                "angle": 4.0,
                "is_primary": True
            }]

        # 2. Transition Priority: CLOSING
        closing_gates = [g for g in gates if g["state"] == "CLOSING"]
        if closing_gates:
            best_closing = max(closing_gates, key=lambda g: g["conf"] * ((g["box"][2]-g["box"][0])*(g["box"][3]-g["box"][1]))**0.5)
            best_closing["is_primary"] = True
            return [best_closing]

        # 3. Upright OPEN Gate: Select the dominant barrier arm
        # Ranked by confidence and physical presence (area)
        best_open = max(gates, key=lambda g: g["conf"] * ((g["box"][2]-g["box"][0])*(g["box"][3]-g["box"][1]))**0.5)
        best_open["is_primary"] = True
        return [best_open]

    def reset_history(self):
        """Clears state history buffer when switching streams/media."""
        self.state_history.clear()
        self.current_state = "UNKNOWN"

    def process_frame(self, frame: np.ndarray, is_static_image: bool = False, draw: bool = True) -> Dict[str, Any]:
        """
        Runs fine-tuned YOLO prediction and isolates the primary gate barrier.
        """
        h, w = frame.shape[:2]
        if self.is_engine:
            results = self.model(frame, imgsz=self.engine_imgsz, conf=self.conf_threshold, iou=0.45, verbose=False)[0]
        elif is_static_image:
            results = self.model(frame, imgsz=1024, conf=self.conf_threshold, iou=0.45, verbose=False)[0]
        else:
            fast_imgsz = os.getenv("FAST_IMGSZ")
            if fast_imgsz:
                results = self.model(frame, imgsz=int(fast_imgsz), conf=self.conf_threshold, iou=0.45, verbose=False)[0]
            else:
                results = self.model(frame, conf=self.conf_threshold, iou=0.45, verbose=False)[0]
        
        detected_gates = []
        raw_state = "UNKNOWN"
        max_conf = 0.0
        calculated_angle = 0.0

        for b in results.boxes:
            x1, y1, x2, y2 = [int(v) for v in b.xyxy[0].tolist()]
            conf = float(b.conf[0])
            box_w = x2 - x1
            box_h = y2 - y1
            aspect = box_w / (box_h + 1e-5)  # Width / Height

            # Decision from Bounding Box geometry alone:
            if aspect > 1.3:
                state = "CLOSED"
                angle = 4.0
            elif aspect < 0.8:
                state = "OPEN"
                angle = 75.0
            else:
                state = "CLOSING"
                angle = 40.0

            detected_gates.append({
                "box": (x1, y1, x2, y2),
                "conf": conf,
                "aspect": aspect,
                "state": state,
                "angle": angle
            })

        # Merge overlapping/redundant boxes on the same gate arm
        merged_gates = self._merge_overlapping_gates(detected_gates)

        # Apply Single Primary selection if enabled
        if self.mode == "single_primary":
            final_gates = self._select_primary_gate(merged_gates)
        else:
            final_gates = merged_gates

        if final_gates:
            primary_gate = final_gates[0]
            raw_state = primary_gate["state"]
            calculated_angle = primary_gate["angle"]
            max_conf = primary_gate["conf"]
        else:
            raw_state = "UNKNOWN" if is_static_image else (self.current_state if self.current_state != "UNKNOWN" else "UNKNOWN")
            calculated_angle = 5.0 if raw_state == "CLOSED" else (75.0 if raw_state == "OPEN" else 40.0)
            max_conf = 0.0

        if is_static_image:
            state_out = raw_state
            conf_out = max_conf if max_conf > 0 else 0.0
        else:
            # Debounce state history for video stream
            self.state_history.append(raw_state)
            hist_states = list(self.state_history)
            if len(hist_states) >= 2:
                self.current_state = max(set(hist_states), key=hist_states.count)
            else:
                self.current_state = raw_state
            self.confidence = max_conf if max_conf > 0 else 0.50
            state_out = self.current_state
            conf_out = self.confidence

        annotated = self.draw_annotations(frame.copy(), final_gates) if draw else None

        return {
            "state": state_out,
            "angle": calculated_angle,
            "confidence": round(conf_out, 2),
            "gate_boxes": final_gates,
            "annotated_frame": annotated
        }

    def draw_annotations(self, frame: np.ndarray, detected_gates: Optional[List[Dict]] = None) -> np.ndarray:
        """Draws clean single primary gate bounding box, angle banner, and status HUD."""
        if detected_gates is None:
            detected_gates = self.last_boxes
            
        from vision_hud_renderer import (
            draw_modern_box, draw_pill_badge,
            COLOR_EMERALD, COLOR_AMBER, COLOR_CRIMSON, COLOR_GLASS, COLOR_WHITE
        )

        h, w = frame.shape[:2]

        state_colors = {
            "OPEN": COLOR_EMERALD,       # Emerald Green
            "CLOSING": COLOR_AMBER,      # Amber Warning
            "CLOSED": COLOR_CRIMSON,     # Crimson Red
            "UNKNOWN": (120, 120, 120)
        }
        main_color = state_colors.get(self.current_state, (120, 120, 120))

        # 1. Draw Primary Gate Bounding Box using modern reticle brackets & pill tag
        for idx, g in enumerate(detected_gates):
            box = g["box"]
            box_state = g["state"]
            box_col = state_colors.get(box_state, COLOR_AMBER)
            box_angle = int(g["angle"])
            box_conf = int(g["conf"] * 100)
            
            prefix = "PRIMARY GATE" if self.mode == "single_primary" else f"GATE #{idx+1}"
            title = f"{prefix}: {box_state} {box_conf}%"
            sub = f"Angle: {box_angle} deg"
            is_danger = (box_state == "CLOSED")
            
            draw_modern_box(frame, box, box_col, title, subtitle=sub, is_alert=is_danger)

        # 2. Sleek Top-Left Status Pill Badge (Replaces dated blocky rectangle)
        status_text = f"GATE {self.current_state} | {int(self.confidence * 100)}%"
        draw_pill_badge(frame, status_text, (20, 20),
                        bg_color=COLOR_GLASS, text_color=COLOR_WHITE,
                        dot_color=main_color, border_color=main_color,
                        font_scale=0.55, thickness=1)

        return frame
