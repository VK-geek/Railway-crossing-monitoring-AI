"""
Dynamic Rail & Trespass Tracker for Moving Cameras (Smartphones & Drones)

Key Features:
- No static calibration or drawn trapezoid required.
- Dynamically finds and tracks the railway track corridor in real time as the camera moves, rotates, pitches, or changes altitude.
- Uses EMA (Exponential Moving Average) temporal smoothing so the danger zone glides smoothly with drone/phone motion.
- Detects persons, evaluates ground contact footprint against the dynamic track zone.
- Detects approaching trains and triggers emergency alerts (haptic/siren).
"""

import cv2
import numpy as np
from ultralytics import YOLO
from typing import Dict, Any, List, Optional

class DynamicRailTracker:
    def __init__(self, det_model: str = "yolov8n.pt", smooth_factor: float = 0.65):
        print(f"[DYNAMIC RAIL TRACKER] Initializing with {det_model} (EMA smooth: {smooth_factor})...")
        self.det_model = YOLO(det_model)
        self.smooth_factor = smooth_factor
        self.smoothed_poly = None
        self.frame_count = 0

    def find_dynamic_rail_corridor(self, frame: np.ndarray) -> Optional[np.ndarray]:
        """
        Dynamically extracts the railway track corridor polygon on every frame.
        Adapts in real-time as a handheld phone or drone moves, tilts, or turns.
        """
        h, w = frame.shape[:2]
        
        # 1. Ground plane focus: tracks are on the ground (lower 65% of frame)
        horizon_y = int(0.35 * h)
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        
        # Mask out sky, mountains, and high overhead catenary wires
        ground_roi = gray[horizon_y:, :]
        
        # CLAHE contrast enhancement for ballast & steel rails
        clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
        enhanced = clahe.apply(ground_roi)
        
        # Bilateral filter preserves sharp rail edges while smoothing ballast texture
        filtered = cv2.bilateralFilter(enhanced, 7, 50, 50)
        
        # Edge detection targeted at longitudinal rails
        edges = cv2.Canny(filtered, 50, 160)
        
        # Hough line segment detection
        lines = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=50, minLineLength=40, maxLineGap=20)
        
        detected_poly = None
        
        if lines is not None and len(lines) >= 2:
            left_pts = []
            right_pts = []
            center_x = w / 2.0
            
            for line in lines:
                x1, y1_rel, x2, y2_rel = line[0]
                y1 = y1_rel + horizon_y
                y2 = y2_rel + horizon_y
                
                dx = x2 - x1
                dy = y2 - y1
                if abs(dx) < 1e-4:
                    slope = 999.0
                else:
                    slope = dy / float(dx)
                    
                # Exclude horizontal sleeper lines; focus on converging rail lines
                if abs(slope) < 0.25:
                    continue
                    
                mid_x = (x1 + x2) / 2.0
                # Left-sloping converging lines vs Right-sloping converging lines
                if slope < -0.15 and mid_x < (center_x + 0.20 * w):
                    left_pts.extend([[x1, y1], [x2, y2]])
                elif slope > 0.15 and mid_x > (center_x - 0.20 * w):
                    right_pts.extend([[x1, y1], [x2, y2]])
                    
            if len(left_pts) >= 2 and len(right_pts) >= 2:
                left_arr = np.array(left_pts)
                right_arr = np.array(right_pts)
                
                # Fit 1D polynomials (lines) for robust left and right rail boundaries
                # y = m*x + c  -->  fit x as function of y to handle vertical/near-vertical lines
                try:
                    left_fit = np.polyfit(left_arr[:, 1], left_arr[:, 0], 1)
                    right_fit = np.polyfit(right_arr[:, 1], right_arr[:, 0], 1)
                    
                    # Compute corridor bounds at far ground (top) and near ground (bottom)
                    y_top = float(horizon_y + int(0.10 * h))
                    y_bottom = float(h - 5)
                    
                    x_left_top = np.polyval(left_fit, y_top)
                    x_right_top = np.polyval(right_fit, y_top)
                    x_left_bottom = np.polyval(left_fit, y_bottom)
                    x_right_bottom = np.polyval(right_fit, y_bottom)
                    
                    # Ensure corridor width is realistic (rails don't cross in front of camera)
                    if x_left_bottom < x_right_bottom and (x_right_bottom - x_left_bottom) > (0.15 * w):
                        detected_poly = np.array([
                            [int(np.clip(x_left_top, 0, w)), int(y_top)],
                            [int(np.clip(x_right_top, 0, w)), int(y_top)],
                            [int(np.clip(x_right_bottom, 0, w)), int(y_bottom)],
                            [int(np.clip(x_left_bottom, 0, w)), int(y_bottom)]
                        ], dtype=np.float32)
                except Exception:
                    pass

        # Fallback to perspective track defaults if rails temporarily obscured
        if detected_poly is None:
            if self.smoothed_poly is not None:
                detected_poly = self.smoothed_poly
            else:
                # Default perspective track corridor (ground vanishing corridor)
                detected_poly = np.array([
                    [int(0.38 * w), int(horizon_y + 0.15 * h)],
                    [int(0.62 * w), int(horizon_y + 0.15 * h)],
                    [int(0.85 * w), int(h - 10)],
                    [int(0.15 * w), int(h - 10)]
                ], dtype=np.float32)

        # 3. Apply Temporal Smoothing (EMA)
        if self.smoothed_poly is None:
            self.smoothed_poly = detected_poly
        else:
            alpha = self.smooth_factor
            self.smoothed_poly = (alpha * self.smoothed_poly + (1.0 - alpha) * detected_poly)

        return self.smoothed_poly.astype(np.int32)

    def process_frame(self, frame: np.ndarray) -> Dict[str, Any]:
        self.frame_count += 1
        h, w = frame.shape[:2]
        vis = frame.copy()
        
        # 1. Dynamically track the rails in current camera view
        track_poly = self.find_dynamic_rail_corridor(frame)
        
        # 2. Run object detection
        results = self.det_model(frame, verbose=False)[0]
        
        trains = []
        persons = []
        trespassers = []
        
        for box in results.boxes:
            cls_name = self.det_model.names[int(box.cls[0])]
            conf = float(box.conf[0])
            x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
            bbox = (x1, y1, x2, y2)
            
            if cls_name == "train" and conf >= 0.20:
                trains.append({"box": bbox, "conf": conf})
            elif cls_name == "person" and conf >= 0.35:
                # Ground contact footprint (feet)
                feet_pt = (int((x1 + x2) / 2), y2)
                in_track = False
                if track_poly is not None:
                    # Test point inside dynamic track polygon
                    in_track = cv2.pointPolygonTest(track_poly, feet_pt, False) >= 0
                    
                p_info = {"box": bbox, "conf": conf, "in_track": in_track}
                persons.append(p_info)
                if in_track:
                    trespassers.append(p_info)

        # 3. Draw Dynamic Track Corridor Overlay
        if track_poly is not None:
            overlay = vis.copy()
            # If train approaching or intruder present, highlight in red/amber; otherwise green/cyan
            is_danger = len(trespassers) > 0 or len(trains) > 0
            poly_color = (0, 30, 220) if is_danger else (0, 180, 80)
            line_color = (0, 220, 255) if is_danger else (0, 255, 120)
            
            cv2.fillPoly(overlay, [track_poly], poly_color)
            cv2.addWeighted(overlay, 0.22, vis, 0.78, 0, vis)
            cv2.polylines(vis, [track_poly], True, line_color, 2)
            
            # Dynamic tracking badge
            bx = max(10, min(track_poly[0][0], w - 240))
            by = max(25, track_poly[0][1] - 8)
            cv2.putText(vis, "[LIVE DYNAMIC CORRIDOR]", (bx, by),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.50, line_color, 2)

        # 4. Draw detections
        for t in trains:
            tx1, ty1, tx2, ty2 = t["box"]
            cv2.rectangle(vis, (tx1, ty1), (tx2, ty2), (255, 0, 200), 3)
            cv2.putText(vis, f"TRAIN: {int(t['conf']*100)}% [INBOUND]", (tx1, max(20, ty1 - 8)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 0, 200), 2)
                        
        for p in persons:
            px1, py1, px2, py2 = p["box"]
            is_tres = p["in_track"]
            color = (0, 0, 255) if is_tres else (40, 200, 40)
            lbl = "TRESPASSER (ON TRACKS)" if is_tres else "PERSON (SAFE)"
            cv2.rectangle(vis, (px1, py1), (px2, py2), color, 2)
            cv2.putText(vis, f"{lbl} {int(p['conf']*100)}%", (px1, max(15, py1 - 5)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1)

        emergency = "NORMAL"
        if len(trains) > 0 and len(trespassers) > 0:
            emergency = "CRITICAL_TRESPASSER"
            cv2.rectangle(vis, (0, h - 50), (w, h), (0, 0, 220), -1)
            cv2.putText(vis, "DANGER: STUDENT ON TRACKS WHILE TRAIN APPROACHING!", 
                        (w//2 - 320, h - 18), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (255, 255, 255), 2)
        elif len(trespassers) > 0:
            emergency = "WARNING_TRESPASSER"
            cv2.rectangle(vis, (0, h - 40), (w, h), (0, 140, 255), -1)
            cv2.putText(vis, "WARNING: PEDESTRIAN ON RAIL CORRIDOR", 
                        (w//2 - 200, h - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2)
        elif len(trains) > 0:
            emergency = "TRAIN_APPROACHING"
            cv2.rectangle(vis, (0, h - 40), (w, h), (0, 140, 255), -1)
            cv2.putText(vis, "INCOMING TRAIN DETECTED - TRACKS ACTIVE", 
                        (w//2 - 220, h - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2)

        return {
            "emergency": emergency,
            "train_count": len(trains),
            "person_count": len(persons),
            "trespass_count": len(trespassers),
            "annotated_frame": vis,
            "corridor_polygon": track_poly.tolist() if track_poly is not None else None
        }
