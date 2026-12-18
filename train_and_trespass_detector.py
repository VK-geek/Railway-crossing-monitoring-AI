"""
Train and Pedestrian Trespass Detection Engine
Uses YOLOv8 to:
1. Detect incoming trains & track bounding box expansion (approach estimation)
2. Detect pedestrian / student trespassing in the track danger zone
"""

import os
import cv2
import numpy as np
if not hasattr(np, "bool"):
    np.bool = bool
from ultralytics import YOLO
from typing import Dict, Any, List, Optional
from collections import deque
from vision_hud_renderer import (
    draw_modern_box, draw_crossing_corridor, draw_hud_banner,
    COLOR_EMERALD, COLOR_AMBER, COLOR_CRIMSON, COLOR_PURPLE, COLOR_GLASS
)

class TrainAndTrespassDetector:
    # Only the 10 COCO classes used by crossing safety (person, vehicles, train, bags)
    TARGET_CLASSES = [0, 1, 2, 3, 5, 6, 7, 24, 25, 26]

    def __init__(self, model_name: str = "yolov8n.pt", danger_roi: Optional[List[float]] = None):
        base = os.path.splitext(model_name)[0]
        engine_320 = base + "_320.engine"
        engine_path = base + ".engine"
        if os.path.exists(engine_320):
            self.is_engine = True
            self.engine_imgsz = 320
            load_path = engine_320
        elif os.path.exists(engine_path):
            self.is_engine = True
            self.engine_imgsz = int(os.getenv("TRT_IMGSZ", "416"))
            load_path = engine_path
        else:
            self.is_engine = False
            self.engine_imgsz = int(os.getenv("TRT_IMGSZ", "416"))
            load_path = model_name
        print(f"[TRAIN/TRESPASS DETECTOR] Loading {load_path} (TRT: {self.is_engine}, imgsz: {self.engine_imgsz if self.is_engine else 'auto'})...")
        self.model = YOLO(load_path, task="detect") if self.is_engine else YOLO(load_path)
        # danger_roi can be [xmin, ymin, xmax, ymax] normalized (0.0 - 1.0) or list of (x,y) points
        self.danger_roi = danger_roi
        self.train_box_history = deque(maxlen=10) # Track bounding box sizes
        self.is_train_approaching = False
        self.train_speed_metric = 0.0

    def is_in_danger_roi(self, bbox: tuple, w: int, h: int) -> bool:
        """Checks if a person's ground contact point (feet) is within the danger ROI."""
        if not self.danger_roi:
            return False  # If no ROI specified, do not raise false intruder alarms
        
        x1, y1, x2, y2 = bbox
        feet_x = ((x1 + x2) / 2.0) / float(w)
        feet_y = float(y2) / float(h)
        
        if len(self.danger_roi) == 4 and not isinstance(self.danger_roi[0], (list, tuple)):
            # [xmin, ymin, xmax, ymax]
            rx1, ry1, rx2, ry2 = self.danger_roi
            return rx1 <= feet_x <= rx2 and ry1 <= feet_y <= ry2
        else:
            # Polygon check
            poly = np.array([[int(p[0]*w), int(p[1]*h)] for p in self.danger_roi], np.int32)
            return cv2.pointPolygonTest(poly, (int((x1+x2)/2), y2), False) >= 0

    def _classify_hsv_color(self, crop_bgr: np.ndarray, is_pants: bool = False) -> str:
        """Classifies the dominant color of a clothing/bag crop using median HSV."""
        if crop_bgr is None or crop_bgr.size == 0:
            return ""
        small = cv2.resize(crop_bgr, (24, 24), interpolation=cv2.INTER_AREA)
        hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
        h_med = float(np.median(hsv[:, :, 0]))
        s_med = float(np.median(hsv[:, :, 1]))
        v_med = float(np.median(hsv[:, :, 2]))

        if v_med < 55:
            return "black"
        if s_med < 45:
            return "white" if v_med > 160 else "grey"

        if h_med < 10 or h_med >= 165:
            return "red"
        if 10 <= h_med < 22:
            if is_pants and s_med < 135:
                return "khaki"
            return "brown" if v_med < 135 else "orange"
        if 22 <= h_med < 36:
            return "khaki" if (is_pants and s_med < 125) else "yellow"
        if 36 <= h_med < 85:
            return "green"
        if 85 <= h_med < 130:
            return "blue"
        return "purple"

    @staticmethod
    def _boxes_near_or_overlap(b1: tuple, b2: tuple, margin_px: int = 25) -> bool:
        x1, y1, x2, y2 = b1
        ax1, ay1, ax2, ay2 = b2
        return not (x2 + margin_px < ax1 or ax2 + margin_px < x1 or
                    y2 + margin_px < ay1 or ay2 + margin_px < y1)

    def _describe_person(self, frame: np.ndarray, bbox: tuple,
                         accessories: List[Dict], rides: List[Dict],
                         w: int, h: int) -> Dict[str, Any]:
        """Extracts clothing color, college uniform pattern, carried items, and position."""
        x1, y1, x2, y2 = bbox
        bw = max(1, x2 - x1)
        bh = max(1, y2 - y1)

        # Torso & pants crops (central horizontal strip to avoid background)
        tx1 = max(0, int(x1 + 0.25 * bw))
        tx2 = min(w, int(x2 - 0.25 * bw))
        ty1 = max(0, int(y1 + 0.18 * bh))
        ty2 = min(h, int(y1 + 0.48 * bh))
        shirt_color = self._classify_hsv_color(frame[ty1:ty2, tx1:tx2], is_pants=False)

        px1 = max(0, int(x1 + 0.22 * bw))
        px2 = min(w, int(x2 - 0.22 * bw))
        py1 = max(0, int(y1 + 0.52 * bh))
        py2 = min(h, int(y1 + 0.85 * bh))
        pants_color = self._classify_hsv_color(frame[py1:py2, px1:px2], is_pants=True)

        is_uniform = (shirt_color in ["white", "grey"]) and (pants_color in ["khaki", "brown"])

        # Check riding a bicycle or motorcycle
        ride_type = None
        for r in rides:
            if self._boxes_near_or_overlap(bbox, r["box"], margin_px=int(0.2 * bw)):
                ride_type = r["type"]
                break

        # Check carried backpack / handbag / umbrella
        bag_desc = ""
        for acc in accessories:
            if self._boxes_near_or_overlap(bbox, acc["box"], margin_px=int(0.15 * bw)):
                ax1, ay1, ax2, ay2 = acc["box"]
                b_col = self._classify_hsv_color(frame[max(0, ay1):min(h, ay2), max(0, ax1):min(w, ax2)])
                item_name = acc["type"]
                if b_col and item_name == "backpack":
                    bag_desc = f"with a {b_col} backpack"
                else:
                    bag_desc = f"with a {item_name}"
                break

        # Track horizontal position
        cx = (x1 + x2) / (2.0 * w)
        if cx < 0.35:
            pos_phrase = "on the left side of the tracks"
        elif cx <= 0.65:
            pos_phrase = "in the middle of the tracks"
        else:
            pos_phrase = "on the right side of the tracks"

        # Compose spoken identity
        if ride_type == "bicycle":
            noun = "Cyclist"
        elif ride_type == "motorcycle":
            noun = "Two-wheeler rider"
        elif is_uniform:
            noun = "Student"
        else:
            noun = "Person"

        if is_uniform:
            attire = "in college uniform"
            short_tag = "UNIFORM"
        elif shirt_color:
            attire = f"in the {shirt_color} shirt"
            short_tag = f"{shirt_color.upper()} SHIRT"
        else:
            attire = ""
            short_tag = "INTRUDER"

        if bag_desc:
            short_tag += " + BAG"

        parts = [noun, attire, bag_desc, pos_phrase]
        spoken_desc = " ".join(p for p in parts if p)
        return {
            "spoken_desc": spoken_desc,
            "short_tag": short_tag,
            "shirt_color": shirt_color,
            "is_uniform": is_uniform,
            "has_bag": bool(bag_desc),
            "position": pos_phrase
        }

    def _build_voice_callout(self, trespassers: List[Dict], train_detected: bool, is_gate_closed: bool) -> str:
        """Generates a targeted PA speaker announcement for trespassers."""
        if not trespassers or not is_gate_closed:
            return ""
        prefix = "Emergency! Train approaching!" if train_detected else "Attention! Gate is closed."
        if len(trespassers) == 1:
            desc = trespassers[0].get("spoken_desc", "Person on the tracks")
            return f"{prefix} {desc}, please step back immediately!"
        # Multiple trespassers
        all_uniform = all(t.get("is_uniform") for t in trespassers)
        if all_uniform:
            return f"{prefix} {len(trespassers)} students in college uniform on the tracks, clear the crossing zone immediately!"
        first_desc = trespassers[0].get("spoken_desc", "Person on the tracks")
        return f"{prefix} {len(trespassers)} people on the tracks including {first_desc}, step back immediately!"

    def process_frame(self, frame: np.ndarray, is_gate_closed: bool = False) -> Dict[str, Any]:
        h, w = frame.shape[:2]
        if self.is_engine:
            results = self.model(frame, imgsz=self.engine_imgsz, classes=self.TARGET_CLASSES, verbose=False)[0]
        else:
            fast_imgsz = os.getenv("FAST_IMGSZ")
            if fast_imgsz:
                results = self.model(frame, imgsz=int(fast_imgsz), classes=self.TARGET_CLASSES, verbose=False)[0]
            else:
                results = self.model(frame, classes=self.TARGET_CLASSES, verbose=False)[0]
        
        trains = []
        persons = []
        trespassers = []
        vehicles = []
        accessories = []
        rides = []
        
        for box in results.boxes:
            cls_id = int(box.cls[0])
            cls_name = self.model.names[cls_id]
            conf = float(box.conf[0])
            
            # Allow distant train detections at conf >= 0.20; other classes at 0.35
            min_thresh = 0.20 if cls_name == "train" else 0.35
            if conf < min_thresh:
                continue

            x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
            bbox = (x1, y1, x2, y2)
            
            if cls_name == "train":
                trains.append({"box": bbox, "conf": conf})
            elif cls_name == "person":
                in_roi = self.is_in_danger_roi(bbox, w, h)
                p_info = {"box": bbox, "conf": conf, "in_roi": in_roi}
                persons.append(p_info)
                if in_roi and is_gate_closed:
                    trespassers.append(p_info)
            elif cls_name in ["backpack", "handbag", "umbrella"]:
                accessories.append({"box": bbox, "conf": conf, "type": cls_name})
            elif cls_name in ["bicycle", "motorcycle"]:
                rides.append({"box": bbox, "conf": conf, "type": cls_name})
                vehicles.append({"box": bbox, "conf": conf, "type": cls_name})
            elif cls_name in ["car", "truck", "bus"]:
                vehicles.append({"box": bbox, "conf": conf, "type": cls_name})

        # Enrich trespassers with visual identity cues (shirt color, uniform, bag, position)
        for t in trespassers:
            attr = self._describe_person(frame, t["box"], accessories, rides, w, h)
            t.update(attr)

        # Train approach speed calculation (area expansion over time)
        train_detected = len(trains) > 0
        train_occupancy_ratio = 0.0
        if train_detected:
            # Calculate total train screen occupancy ratio across all detected train boxes
            total_train_area = sum((t["box"][2]-t["box"][0]) * (t["box"][3]-t["box"][1]) for t in trains)
            train_occupancy_ratio = min(1.0, total_train_area / float(w * h))
            
            largest_train = max(trains, key=lambda t: (t["box"][2]-t["box"][0]) * (t["box"][3]-t["box"][1]))
            tx1, ty1, tx2, ty2 = largest_train["box"]
            area = (tx2 - tx1) * (ty2 - ty1)
            self.train_box_history.append(area)
            
            if len(self.train_box_history) >= 4:
                # If area is growing steadily, train is getting closer
                diffs = [self.train_box_history[i] - self.train_box_history[i-1] 
                         for i in range(1, len(self.train_box_history))]
                avg_growth = sum(diffs) / len(diffs)
                self.train_speed_metric = avg_growth / (float(w * h) + 1e-5)
                self.is_train_approaching = avg_growth > 50 or area > (0.15 * w * h)
            else:
                self.is_train_approaching = True
        else:
            self.train_box_history.clear()
            self.is_train_approaching = False
            self.train_speed_metric = 0.0

        # Trespassing check: ONLY evaluate when crossing_zone danger_roi is configured
        trespassing_students = len(trespassers) if self.danger_roi else 0
        emergency_level = "NORMAL"
        
        # STRICT DANGER CONDITION: ONLY trigger DANGER when:
        # 1. A train is present / approaching AND
        # 2. Gate is confirmed closed AND
        # 3. An intruder / person is physically inside the restricted crossing zone
        if train_detected and is_gate_closed and trespassing_students > 0:
            emergency_level = "CRITICAL_TRESPASSER"
        elif train_detected and is_gate_closed:
            emergency_level = "TRAIN_APPROACHING"
        elif is_gate_closed and trespassing_students > 0:
            emergency_level = "WARNING_TRESPASSER"
        elif train_detected:
            emergency_level = "TRAIN_PRESENT"

        voice_callout = self._build_voice_callout(trespassers, train_detected, is_gate_closed) if self.danger_roi else ""
        trespasser_descriptions = [t.get("spoken_desc", "") for t in trespassers] if self.danger_roi else []

        annotated = self.draw_annotations(frame.copy(), trains, persons, vehicles, emergency_level, is_gate_closed)
        
        return {
            "train_detected": train_detected,
            "train_approaching": self.is_train_approaching,
            "train_occupancy_ratio": round(train_occupancy_ratio, 3),
            "train_count": len(trains),
            "person_count": len(persons),
            "persons_in_roi": sum(1 for p in persons if p.get("in_roi", False)),
            "trespass_count": trespassing_students,
            "voice_callout": voice_callout,
            "trespasser_descriptions": trespasser_descriptions,
            "emergency_level": emergency_level,
            "annotated_frame": annotated
        }

    def draw_annotations(self, frame: np.ndarray, trains: List[Dict], persons: List[Dict], 
                         vehicles: List[Dict], emergency_level: str, is_gate_closed: bool = False) -> np.ndarray:
        h, w = frame.shape[:2]

        # 1. Draw Modern High-Definition Restricted Crossing Corridor
        if self.danger_roi:
            is_active_danger = (emergency_level == "CRITICAL_TRESPASSER")
            draw_crossing_corridor(frame, self.danger_roi, is_active_danger=is_active_danger)

        # 2. Draw Trains (Neon Violet / Purple Cyber Reticle)
        for t in trains:
            tx1, ty1, tx2, ty2 = t["box"]
            t_conf = int(t["conf"] * 100)
            t_sub = "INBOUND" if self.is_train_approaching else "PRESENT"
            draw_modern_box(frame, (tx1, ty1, tx2, ty2), COLOR_PURPLE, 
                            f"TRAIN {t_conf}%", subtitle=t_sub)

        # 3. Draw Persons (Safe Emerald vs Crimson Flare for Intruder)
        for p in persons:
            px1, py1, px2, py2 = p["box"]
            p_conf = int(p["conf"] * 100)
            is_in_roi = p.get("in_roi", False)
            
            # Person is an illegal trespasser ONLY if gate is closed AND they are inside the ROI
            is_trespass = is_in_roi and is_gate_closed
            if is_trespass:
                tag = p.get("short_tag", "ON TRACKS")
                draw_modern_box(frame, (px1, py1, px2, py2), COLOR_CRIMSON, 
                                f"TRESPASSER {p_conf}%", subtitle=tag, is_alert=True)
            else:
                draw_modern_box(frame, (px1, py1, px2, py2), COLOR_EMERALD, 
                                f"PERSON {p_conf}%", subtitle="SAFE")

        # 4. Floating Glassmorphic HUD Emergency Banner
        if emergency_level == "CRITICAL_TRESPASSER":
            draw_hud_banner(frame, "STUDENT ON TRACKS WHILE TRAIN APPROACHING", 
                            "ACTIVE EMERGENCY ALERT DISPATCHED", level="DANGER")
        elif emergency_level == "TRAIN_APPROACHING":
            draw_hud_banner(frame, "INCOMING TRAIN DETECTED", 
                            "TRACKS ACTIVE - GATE CLOSED - ROAD CLEAR", level="WARNING")
        elif emergency_level == "WARNING_TRESPASSER":
            draw_hud_banner(frame, "PEDESTRIAN ON RAIL BED", 
                            "GATE IS CLOSED - STAY OFF CROSSING", level="WARNING")

        return frame
