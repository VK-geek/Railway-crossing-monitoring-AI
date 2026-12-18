"""
Modern High-Definition Vision HUD Renderer
Replaces dated OpenCV drawings with sleek, anti-aliased cyber/aerospace vision aesthetics:
- Fine corner-bracket reticles (no chunky solid cages)
- Semi-transparent frosted-glass pill badges with status indicator dots
- Floating glassmorphic HUD banners with anti-aliasing (cv2.LINE_AA)
- Crisp dashed polygon boundaries for the Restricted Crossing Zone
"""

import cv2
import numpy as np
from typing import Tuple, List, Optional

# Color Palette (BGR)
COLOR_EMERALD = (80, 210, 60)      # Safe Green
COLOR_AMBER   = (0, 165, 255)      # Caution Amber / Orange
COLOR_CRIMSON = (40, 40, 240)      # High Danger Red
COLOR_CYAN    = (255, 220, 0)      # Electric Cyan
COLOR_PURPLE  = (255, 60, 200)     # Train Neon Purple
COLOR_GLASS   = (15, 23, 42)       # Dark Frosted Glass Slate
COLOR_WHITE   = (255, 255, 255)

def draw_pill_badge(img: np.ndarray, text: str, pos: Tuple[int, int], 
                    bg_color: Tuple[int, int, int] = COLOR_GLASS,
                    text_color: Tuple[int, int, int] = COLOR_WHITE,
                    dot_color: Optional[Tuple[int, int, int]] = None,
                    border_color: Optional[Tuple[int, int, int]] = None,
                    font_scale: float = 0.50, thickness: int = 1) -> Tuple[int, int]:
    """Draws a sleek modern translucent pill badge with anti-aliased text and optional status dot."""
    x, y = pos
    font = cv2.FONT_HERSHEY_DUPLEX
    (tw, th), baseline = cv2.getTextSize(text, font, font_scale, thickness)
    
    pad_x = 12
    pad_y = 7
    dot_radius = 4 if dot_color else 0
    dot_space = (dot_radius * 2 + 8) if dot_color else 0
    
    w_badge = tw + pad_x * 2 + dot_space
    h_badge = th + pad_y * 2
    
    # Keep badge inside frame bounds
    h_img, w_img = img.shape[:2]
    x = max(6, min(x, w_img - w_badge - 6))
    y = max(6, min(y, h_img - h_badge - 6))
    
    # Translucent glass fill (slice-only blend for high FPS on Jetson)
    x2 = min(w_img, x + w_badge)
    y2 = min(h_img, y + h_badge)
    if x2 > x and y2 > y:
        roi = img[y:y2, x:x2]
        bg_patch = np.full_like(roi, bg_color)
        cv2.addWeighted(bg_patch, 0.85, roi, 0.15, 0, roi)
    
    # 1px border
    b_col = border_color if border_color else bg_color
    cv2.rectangle(img, (x, y), (x + w_badge, y + h_badge), b_col, 1, cv2.LINE_AA)
    
    # Status indicator dot
    text_start_x = x + pad_x
    if dot_color:
        dot_center = (x + pad_x + dot_radius, y + h_badge // 2)
        cv2.circle(img, dot_center, dot_radius, dot_color, -1, cv2.LINE_AA)
        text_start_x += dot_space
        
    text_y = y + pad_y + th - 2
    cv2.putText(img, text, (text_start_x, text_y), font, font_scale, text_color, thickness, cv2.LINE_AA)
    return (w_badge, h_badge)

def draw_modern_box(img: np.ndarray, box: Tuple[int, int, int, int], 
                    color: Tuple[int, int, int], title: str, 
                    subtitle: Optional[str] = None, is_alert: bool = False):
    """Draws sleek corner-bracket reticles with modern pill labels."""
    x1, y1, x2, y2 = box
    h_img, w_img = img.shape[:2]
    
    # 1. Soft interior tint (slice-only blend for high FPS on Jetson)
    cx1, cy1 = max(0, x1), max(0, y1)
    cx2, cy2 = min(w_img, x2), min(h_img, y2)
    alpha = 0.12 if is_alert else 0.05
    if cx2 > cx1 and cy2 > cy1:
        roi = img[cy1:cy2, cx1:cx2]
        tint = np.full_like(roi, color)
        cv2.addWeighted(tint, alpha, roi, 1.0 - alpha, 0, roi)
    
    # 2. Fine boundary outline
    cv2.rectangle(img, (x1, y1), (x2, y2), color, 1, cv2.LINE_AA)
    
    # 3. High-tech corner brackets
    c_len = max(10, min(24, (x2 - x1) // 5, (y2 - y1) // 5))
    c_thick = 3 if is_alert else 2
    c_color = (255, 255, 255) if is_alert else color
    
    # Top-Left
    cv2.line(img, (x1, y1), (x1 + c_len, y1), c_color, c_thick, cv2.LINE_AA)
    cv2.line(img, (x1, y1), (x1, y1 + c_len), c_color, c_thick, cv2.LINE_AA)
    # Top-Right
    cv2.line(img, (x2, y1), (x2 - c_len, y1), c_color, c_thick, cv2.LINE_AA)
    cv2.line(img, (x2, y1), (x2, y1 + c_len), c_color, c_thick, cv2.LINE_AA)
    # Bottom-Left
    cv2.line(img, (x1, y2), (x1 + c_len, y2), c_color, c_thick, cv2.LINE_AA)
    cv2.line(img, (x1, y2), (x1, y2 - c_len), c_color, c_thick, cv2.LINE_AA)
    # Bottom-Right
    cv2.line(img, (x2, y2), (x2 - c_len, y2), c_color, c_thick, cv2.LINE_AA)
    cv2.line(img, (x2, y2), (x2, y2 - c_len), c_color, c_thick, cv2.LINE_AA)
    
    # 4. Top pill label
    dot = (0, 0, 255) if is_alert else color
    badge_text = title if not subtitle else f"{title} | {subtitle}"
    badge_y = max(8, y1 - 28)
    draw_pill_badge(img, badge_text, (x1, badge_y), 
                    bg_color=COLOR_GLASS, text_color=COLOR_WHITE, 
                    dot_color=dot, border_color=color, font_scale=0.48)

def draw_crossing_corridor(img: np.ndarray, polygon_norm: List[List[float]], is_active_danger: bool = False):
    """Draws a clean, modern perspective crossing corridor with dashed perimeter."""
    h, w = img.shape[:2]
    pts = np.array([[int(p[0] * w), int(p[1] * h)] for p in polygon_norm], np.int32)
    
    # 1. Translucent crimson tint (slice-only blend for high FPS on Jetson)
    rx, ry, rw, rh = cv2.boundingRect(pts)
    rx1, ry1 = max(0, rx), max(0, ry)
    rx2, ry2 = min(w, rx + rw), min(h, ry + rh)
    fill_col = (0, 20, 200) if is_active_danger else (0, 15, 140)
    if rx2 > rx1 and ry2 > ry1:
        roi = img[ry1:ry2, rx1:rx2]
        overlay = roi.copy()
        shifted_pts = pts - np.array([rx1, ry1], dtype=np.int32)
        cv2.fillPoly(overlay, [shifted_pts], fill_col)
        cv2.addWeighted(overlay, 0.22, roi, 0.78, 0, roi)
    
    # 2. Modern dashed border (alternating Cyber Amber and Neon Ruby)
    n_pts = len(pts)
    dash_len = 16
    for i in range(n_pts):
        p1 = pts[i].astype(float)
        p2 = pts[(i + 1) % n_pts].astype(float)
        dist = np.linalg.norm(p2 - p1)
        if dist > 2:
            num_d = max(1, int(dist / dash_len))
            for d in range(num_d):
                s = p1 + (p2 - p1) * (d / num_d)
                e = p1 + (p2 - p1) * ((d + 0.6) / num_d)
                color = COLOR_AMBER if d % 2 == 0 else (0, 0, 255)
                cv2.line(img, (int(s[0]), int(s[1])), (int(e[0]), int(e[1])), color, 2, cv2.LINE_AA)
                
    # 3. Sleek Floating Center Badge
    cx = int(np.mean(pts[:, 0])) - 110
    cy = int(np.max(pts[:, 1])) - 28
    badge_label = "RESTRICTED CROSSING ZONE"
    dot = COLOR_CRIMSON if is_active_danger else COLOR_AMBER
    draw_pill_badge(img, badge_label, (cx, cy), 
                    bg_color=COLOR_GLASS, text_color=COLOR_WHITE, 
                    dot_color=dot, border_color=dot, font_scale=0.52, thickness=1)

def draw_hud_banner(img: np.ndarray, status_title: str, status_sub: str, level: str = "NORMAL"):
    """
    Renders a centered floating glassmorphic emergency HUD banner.
    level can be: 'DANGER', 'WARNING', 'SAFE', 'NORMAL'
    """
    h, w = img.shape[:2]
    
    if level == "DANGER":
        bg_bar = (0, 10, 180)
        border_col = (0, 40, 255)
        icon_str = "[!] DANGER: "
    elif level == "WARNING":
        bg_bar = (0, 80, 180)
        border_col = (0, 180, 255)
        icon_str = "[*] CAUTION: "
    elif level == "SAFE":
        bg_bar = (20, 80, 20)
        border_col = (60, 200, 60)
        icon_str = "[OK] "
    else:
        return img  # No banner needed for quiet normal state
        
    full_text = f"{icon_str}{status_title} - {status_sub}"
    font = cv2.FONT_HERSHEY_DUPLEX
    font_scale = 0.58
    (tw, th), _ = cv2.getTextSize(full_text, font, font_scale, 1)
    
    bw = tw + 40
    bh = th + 24
    bx = (w - bw) // 2
    by = h - bh - 16
    
    # Glassmorphic floating banner (slice-only blend for high FPS on Jetson)
    bx1, by1 = max(0, bx), max(0, by)
    bx2, by2 = min(w, bx + bw), min(h, by + bh)
    if bx2 > bx1 and by2 > by1:
        roi = img[by1:by2, bx1:bx2]
        bg_patch = np.full_like(roi, bg_bar)
        cv2.addWeighted(bg_patch, 0.88, roi, 0.12, 0, roi)
    
    cv2.rectangle(img, (bx, by), (bx + bw, by + bh), border_col, 2, cv2.LINE_AA)
    
    # Pulsing glow line on top of banner
    cv2.line(img, (bx + 2, by), (bx + bw - 2, by), (255, 255, 255), 2, cv2.LINE_AA)
    
    cv2.putText(img, full_text, (bx + 20, by + th + 10), font, font_scale, COLOR_WHITE, 1, cv2.LINE_AA)
    return img
