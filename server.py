"""
FastAPI Server & Video Streaming Backend
Powers the Amrita Railway Level-Crossing Safety System MVP.
Features:
- Live MJPEG video stream with stabilized Gate Open/Closed detection
- Upload API: Upload any photo or video directly from browser to detect gate state
- Real-time telemetry REST API
"""

import os
import cv2
import time
import shutil
import threading
import numpy as np
from typing import Optional, List, Dict, Any
from fastapi import FastAPI, UploadFile, File, Form
from fastapi.staticfiles import StaticFiles
from fastapi.responses import StreamingResponse, JSONResponse, Response, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from system_controller import CrossingSystemController

app = FastAPI(title="Amrita Railway Crossing Safety System")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

os.makedirs("data/uploads", exist_ok=True)
controller = CrossingSystemController()

class VideoSourceManager:
    SOURCES = {
        "crossing_zone_intruder": {
            "name": "Concept View (Intruder in Restricted Zone)",
            "type": "image",
            "path": "Monsoon Train Crossing in the Hills.png"
        },
        "crossing_zone_clear": {
            "name": "Concept View (Clear Crossing & Approaching Train)",
            "type": "image",
            "path": "Misty Railway Crossing with Approaching Train.png"
        },
        "amrita_crossing_active": {
            "name": "Amrita Video (Active Crossing & Pedestrians)",
            "type": "video",
            "path": "20261020_111019.mp4"
        },
        "amrita_gate_transition": {
            "name": "Amrita Video (Gate Open / Transition)",
            "type": "video",
            "path": "20261020_111002.mp4"
        },
        "amrita_closing_students": {
            "name": "Amrita Photo (Gate Closing & Students)",
            "type": "image",
            "path": "20261020_110627.jpg.jpeg"
        },
        "amrita_closed_gate": {
            "name": "Amrita Photo (Gate Closed)",
            "type": "image",
            "path": "20261020_110625.jpg.jpeg"
        },
        "amrita_trackside": {
            "name": "Amrita Photo (Trackside Pedestrians)",
            "type": "image",
            "path": "20261020_110930.jpg.jpeg"
        },
        "gate_video_oberhaun": {
            "name": "Real Video (Barrier Closing)",
            "type": "video",
            "path": "data/videos/barrier_oberhaun.ogv"
        },
        "train_crossing_video": {
            "name": "Real Video (Freight Train Passing)",
            "type": "video",
            "path": "data/videos/train_freight_crossing.webm"
        },
        "barrier_opening_video": {
            "name": "Real Video (Barrier Opening)",
            "type": "video",
            "path": "data/videos/barrier_opening.ogv"
        },
        "user_train_video": {
            "name": "Your Video: Train Approaching Crossing",
            "type": "video",
            "path": "data/uploads/user_train_approaching_video.mp4"
        },
        "gate_image_closed": {
            "name": "Sample Gate 1 - Fully Closed",
            "type": "image",
            "path": "data/images/sample_gate_1.jpg"
        },
        "gate_image_closing": {
            "name": "Sample Gate 2 - Closing / Mid-Air",
            "type": "image",
            "path": "data/images/sample_gate_2.jpg"
        },
        "gate_image_open": {
            "name": "Sample Gate 3 - Fully Open",
            "type": "image",
            "path": "data/images/sample_gate_3.jpg"
        },
        "webcam": {
            "name": "Laptop Webcam (Live)",
            "type": "webcam",
            "path": 0
        }
    }

    def __init__(self):
        self.current_source_key = "gate_video_oberhaun"
        self.cap = None
        self.static_frame = None
        self.lock = threading.Lock()
        self._init_source(self.current_source_key)

    def _init_source(self, key: str):
        with self.lock:
            if self.cap is not None:
                self.cap.release()
                self.cap = None
            self.static_frame = None
            
            src_info = self.SOURCES.get(key)
            if not src_info:
                key = "gate_video_oberhaun"
                src_info = self.SOURCES[key]
            
            self.current_source_key = key
            
            if src_info["type"] == "image":
                img = cv2.imread(src_info["path"])
                if img is not None:
                    h, w = img.shape[:2]
                    target_w = 800
                    target_h = int(h * (target_w / w))
                    self.static_frame = cv2.resize(img, (target_w, target_h))
            elif src_info["type"] in ["video", "webcam"]:
                self.cap = cv2.VideoCapture(src_info["path"])
                if not self.cap.isOpened():
                    print(f"[ERROR] Could not open video source: {src_info['path']}")

    def get_default_roi(self):
        config_path = "roi_config.json"
        if os.path.exists(config_path):
            try:
                import json
                with open(config_path, "r") as f:
                    cfg = json.load(f)
                    if "crossing_zone_roi" in cfg and "polygon_normalized" in cfg["crossing_zone_roi"]:
                        return cfg["crossing_zone_roi"]["polygon_normalized"]
            except Exception:
                pass
        return [
            [0.324, 0.571],
            [0.749, 0.619],
            [0.702, 0.857],
            [0.064, 0.732]
        ]

    ROIS = {
        "crossing_zone_intruder": [
            [0.324, 0.571],
            [0.749, 0.619],
            [0.702, 0.857],
            [0.064, 0.732]
        ],
        "crossing_zone_clear": [
            [0.324, 0.571],
            [0.749, 0.619],
            [0.702, 0.857],
            [0.064, 0.732]
        ],
        "amrita_closing_students": [0.00, 0.20, 0.45, 0.98],
        "amrita_crossing_active": [0.15, 0.60, 0.95, 1.00]
    }

    def change_source(self, key: str):
        if key in self.SOURCES:
            self._init_source(key)
            controller.gate_detector.reset_history()
            controller.current_state = controller.STATE_GATE_OPEN
            controller.active_alert_message = ""
            controller.alert.siren_active = False
            # If the source does not have a specialized ROI, use the user's calibrated crossing ROI
            active_roi = self.ROIS.get(key) or self.get_default_roi()
            controller.set_danger_roi(active_roi)
            controller.log_event("SOURCE_CHANGE", f"Switched feed to: {self.SOURCES[key]['name']}")
            return True
        return False

    def load_uploaded_file(self, filepath: str, filename: str, is_video: bool):
        with self.lock:
            key = f"upload_{int(time.time())}"
            self.SOURCES[key] = {
                "name": f"Uploaded: {filename}",
                "type": "video" if is_video else "image",
                "path": filepath
            }
        self.change_source(key)
        return key

    def get_frame(self):
        with self.lock:
            if self.static_frame is not None:
                time.sleep(0.04) # Simulate 25 FPS
                return self.static_frame.copy()
            
            if self.cap is not None and self.cap.isOpened():
                ret, frame = self.cap.read()
                if not ret:
                    self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    ret, frame = self.cap.read()
                if ret:
                    h, w = frame.shape[:2]
                    if w > 800:
                        frame = cv2.resize(frame, (800, int(h * (800 / w))))
                    return frame

        blank = np.zeros((480, 640, 3), dtype=np.uint8)
        cv2.putText(blank, "No Video Signal", (180, 240),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
        return blank

def ensure_h264_whatsapp_compatible(filepath: str) -> str:
    """Converts OpenCV's mp4v video to standard H.264 (AVC) + YUV420p for WhatsApp/mobile compatibility."""
    import shutil, subprocess
    ffmpeg_bin = shutil.which("ffmpeg") or r"C:\Users\vishal krishnaa\AppData\Local\Microsoft\WinGet\Links\ffmpeg.EXE"
    if not os.path.exists(ffmpeg_bin) and not shutil.which("ffmpeg"):
        return filepath
    
    temp_out = filepath.replace(".mp4", "_h264.mp4")
    cmd = [
        ffmpeg_bin, "-y",
        "-i", filepath,
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "23",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        temp_out
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if res.returncode == 0 and os.path.exists(temp_out):
            os.replace(temp_out, filepath)
    except Exception as e:
        if os.path.exists(temp_out):
            try: os.remove(temp_out)
            except: pass
    return filepath

class VideoRecorder:
    def __init__(self):
        self.is_recording = False
        self.writer = None
        self.filename = ""
        self.filepath = ""
        self.start_time = 0
        self.frame_count = 0
        self.fps = 20.0
        self.dimensions = None
        self.lock = threading.Lock()

    def start(self, width: int = 800, height: int = 480):
        with self.lock:
            if self.is_recording:
                self.stop()
            os.makedirs("saved_reviews", exist_ok=True)
            timestamp_str = time.strftime("%Y%m%d_%H%M%S")
            gate_state = latest_telemetry.get("gate_state", "CLIP")
            self.filename = f"Amrita_Crossing_{gate_state}_{timestamp_str}.mp4"
            self.filepath = os.path.join("saved_reviews", self.filename)
            self.dimensions = (width, height)
            fourcc = cv2.VideoWriter_fourcc(*'mp4v')
            self.writer = cv2.VideoWriter(self.filepath, fourcc, self.fps, (width, height))
            self.is_recording = True
            self.start_time = time.time()
            self.frame_count = 0
            controller.log_event("RECORD_START", f"Started recording: {self.filename}")
            return self.filename

    def write_frame(self, frame: np.ndarray):
        with self.lock:
            if not self.is_recording or self.writer is None:
                return
            h, w = frame.shape[:2]
            target_w, target_h = self.dimensions if self.dimensions else (w, h)
            if (w, h) != (target_w, target_h):
                frame = cv2.resize(frame, (target_w, target_h))
            self.writer.write(frame)
            self.frame_count += 1
            if time.time() - self.start_time > 120:  # 2 minute auto-cap
                self.stop()

    def stop(self):
        with self.lock:
            if not self.is_recording:
                return None
            self.is_recording = False
            if self.writer is not None:
                self.writer.release()
                self.writer = None
            duration = round(time.time() - self.start_time, 1)
            # Transcode to WhatsApp-compatible H.264
            ensure_h264_whatsapp_compatible(self.filepath)
            controller.log_event("RECORD_SAVED", f"Saved video clip: {self.filename} ({duration}s, {self.frame_count} frames)")
            return {
                "filename": self.filename,
                "filepath": self.filepath,
                "duration": duration,
                "frames": self.frame_count
            }

video_recorder = VideoRecorder()
video_manager = VideoSourceManager()
latest_telemetry = {}

def mjpeg_generator():
    global latest_telemetry
    while True:
        frame = video_manager.get_frame()
        is_image = (video_manager.static_frame is not None)
        t0 = time.time()
        telemetry = controller.process_frame(frame, is_static_image=is_image)
        infer_ms = round((time.time() - t0) * 1000, 1)
        telemetry["inference_ms"] = infer_ms
        telemetry["fps"] = round(1000.0 / max(infer_ms, 1.0), 1)
        latest_telemetry = telemetry

        annotated = telemetry["annotated_frame"]
        if video_recorder.is_recording and annotated is not None:
            video_recorder.write_frame(annotated)

        ret, jpeg = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 70])
        if not ret:
            continue
        
        yield (b"--frame\r\n"
               b"Content-Type: image/jpeg\r\n\r\n" + jpeg.tobytes() + b"\r\n")

@app.get("/video_feed")
def video_feed():
    return StreamingResponse(mjpeg_generator(),
                             media_type="multipart/x-mixed-replace; boundary=frame")

@app.get("/api/sources")
def get_sources():
    return {
        "current": video_manager.current_source_key,
        "available": {k: v["name"] for k, v in video_manager.SOURCES.items()}
    }

class SourceSelect(BaseModel):
    source_key: str

@app.post("/api/set_source")
def set_source(payload: SourceSelect):
    success = video_manager.change_source(payload.source_key)
    return {"success": success, "current": video_manager.current_source_key}

@app.post("/api/upload")
async def upload_file(file: UploadFile = File(...)):
    """Uploads a custom image or video and immediately runs gate detection."""
    safe_filename = file.filename.replace(" ", "_")
    save_path = os.path.join("data", "uploads", safe_filename)
    
    with open(save_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    ext = safe_filename.lower().split(".")[-1]
    is_video = ext in ["mp4", "avi", "mov", "mkv", "webm", "ogv"]

    source_key = video_manager.load_uploaded_file(save_path, safe_filename, is_video)

    # Immediately evaluate first frame for instant response
    if not is_video:
        im = cv2.imread(save_path)
        if im is not None:
            res = controller.gate_detector.process_frame(im)
            controller.log_event("USER_UPLOAD", f"Uploaded {safe_filename} -> Gate: {res['state']} ({res['angle']}°)")
            return {
                "success": True,
                "source_key": source_key,
                "filename": safe_filename,
                "is_video": False,
                "state": res["state"],
                "angle": res["angle"],
                "confidence": res["confidence"]
            }

    controller.log_event("USER_UPLOAD", f"Uploaded video: {safe_filename}")
    return {
        "success": True,
        "source_key": source_key,
        "filename": safe_filename,
        "is_video": is_video,
        "state": "LOADING_STREAM",
        "angle": 0.0
    }

@app.get("/api/status")
def get_status():
    global latest_telemetry
    status_copy = {k: v for k, v in latest_telemetry.items() if k != "annotated_frame"}
    status_copy["events"] = controller.events_log[:15]
    status_copy["alert_history"] = controller.alert.get_history()[:10]
    return status_copy

@app.get("/api/download_snapshot")
def download_snapshot():
    """Captures and downloads the current high-definition annotated frame for reviews."""
    global latest_telemetry
    frame = latest_telemetry.get("annotated_frame")
    if frame is None:
        raw_frame = video_manager.get_frame()
        res = controller.process_frame(raw_frame, is_static_image=(video_manager.static_frame is not None))
        frame = res.get("annotated_frame")
        latest_telemetry = res

    if frame is None:
        return Response(content=b"No frame available", status_code=404)

    # Save a permanent copy on disk in saved_reviews/ folder
    os.makedirs("saved_reviews", exist_ok=True)
    timestamp_str = time.strftime("%Y%m%d_%H%M%S")
    gate_state = latest_telemetry.get("gate_state", "GATE")
    filename = f"Amrita_Crossing_{gate_state}_{timestamp_str}.jpg"
    local_path = os.path.join("saved_reviews", filename)
    cv2.imwrite(local_path, frame, [cv2.IMWRITE_JPEG_QUALITY, 95])
    
    ret, jpeg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 95])
    if not ret:
        return Response(content=b"Encoding error", status_code=500)

    controller.log_event("SNAPSHOT_SAVED", f"Clean report photo saved: {filename}")
    
    return Response(
        content=jpeg.tobytes(),
        media_type="image/jpeg",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Local-Path": local_path
        }
    )

@app.post("/api/video/start_recording")
def start_recording():
    """Starts recording the annotated live stream into an MP4 video."""
    frame = latest_telemetry.get("annotated_frame")
    w, h = (800, 480)
    if frame is not None:
        h, w = frame.shape[:2]
    fname = video_recorder.start(w, h)
    return {"status": "recording", "filename": fname}

@app.post("/api/video/stop_recording")
def stop_recording():
    """Stops the current recording and finalizes the MP4 file."""
    info = video_recorder.stop()
    if not info:
        return {"status": "not_recording"}
    return {
        "status": "saved",
        "filename": info["filename"],
        "duration": info["duration"],
        "frames": info["frames"],
        "download_url": f"/api/download_video/{info['filename']}"
    }

@app.get("/api/download_video/{filename}")
def download_video(filename: str):
    """Downloads an exported or recorded review video clip."""
    safe_name = os.path.basename(filename)
    filepath = os.path.join("saved_reviews", safe_name)
    if not os.path.exists(filepath):
        return Response(content=b"Video file not found", status_code=404)
    return FileResponse(
        filepath,
        media_type="video/mp4",
        filename=safe_name,
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'}
    )

@app.post("/api/video/export_current_video")
def export_current_video():
    """Batch processes the currently selected video source with full annotations and exports as MP4."""
    src_info = video_manager.SOURCES.get(video_manager.current_source_key)
    if not src_info or src_info.get("type") != "video":
        return JSONResponse(status_code=400, content={"error": "The active source is an image, not a video file."})

    video_path = src_info["path"]
    if not os.path.exists(video_path):
        return JSONResponse(status_code=404, content={"error": f"Video source not found: {video_path}"})

    os.makedirs("saved_reviews", exist_ok=True)
    timestamp_str = time.strftime("%Y%m%d_%H%M%S")
    out_filename = f"Amrita_Full_Annotated_{timestamp_str}.mp4"
    out_filepath = os.path.join("saved_reviews", out_filename)

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return JSONResponse(status_code=500, content={"error": "Failed to open video source."})

    fps = cap.get(cv2.CAP_PROP_FPS) or 20.0
    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    writer = None
    frame_count = 0
    max_frames = 500  # Cap at 500 frames (~25s) to guarantee snappy export

    while frame_count < max_frames:
        ret, frame = cap.read()
        if not ret:
            break
        h, w = frame.shape[:2]
        if w > 800:
            frame = cv2.resize(frame, (800, int(h * (800 / w))))
            h, w = frame.shape[:2]

        if writer is None:
            writer = cv2.VideoWriter(out_filepath, fourcc, fps, (w, h))

        res = controller.process_frame(frame, is_static_image=False)
        annotated = res.get("annotated_frame", frame)
        writer.write(annotated)
        frame_count += 1

    cap.release()
    if writer is not None:
        writer.release()

    ensure_h264_whatsapp_compatible(out_filepath)
    controller.log_event("VIDEO_EXPORTED", f"Exported annotated video: {out_filename} ({frame_count} frames)")
    return {
        "success": True,
        "filename": out_filename,
        "frames": frame_count,
        "download_url": f"/api/download_video/{out_filename}"
    }

class AlertRequest(BaseModel):
    reason: str
    message: str

@app.post("/api/trigger_call")
def trigger_call(req: AlertRequest):
    record = controller.alert.dispatch_call_alert(req.reason, req.message)
    controller.alert.trigger_siren(duration_sec=4)
    controller.log_event("MANUAL_ALERT", f"Guard call triggered: {req.reason}")
    return {"status": "ok", "call": record}

import json

# =====================================================================
# Multi-Scene ROI Profile Management & Interactive Testing APIs
# =====================================================================
ROI_PROFILES_PATH = "roi_profiles.json"
ROI_CONFIG_PATH = "roi_config.json"

def load_roi_profiles_data() -> dict:
    if os.path.exists(ROI_PROFILES_PATH):
        try:
            with open(ROI_PROFILES_PATH, "r") as f:
                return json.load(f)
        except Exception:
            pass
    # Fallback to roi_config.json if profiles not yet created
    default_poly = [
        [0.324, 0.571],
        [0.749, 0.619],
        [0.702, 0.857],
        [0.064, 0.732]
    ]
    if os.path.exists(ROI_CONFIG_PATH):
        try:
            with open(ROI_CONFIG_PATH, "r") as f:
                cfg = json.load(f)
                if "crossing_zone_roi" in cfg and "polygon_normalized" in cfg["crossing_zone_roi"]:
                    default_poly = cfg["crossing_zone_roi"]["polygon_normalized"]
        except Exception:
            pass
    initial = {
        "active_profile": "Amrita Main Level-Crossing",
        "profiles": {
            "Amrita Main Level-Crossing": {
                "name": "Amrita Main Level-Crossing",
                "description": "Calibrated 4-point perspective trapezoid for Amrita entrance roadway",
                "polygon_normalized": default_poly,
                "created_at": time.strftime("%Y-%m-%d %H:%M:%S")
            }
        }
    }
    with open(ROI_PROFILES_PATH, "w") as f:
        json.dump(initial, f, indent=2)
    return initial

def save_roi_profiles_data(data: dict):
    with open(ROI_PROFILES_PATH, "w") as f:
        json.dump(data, f, indent=2)

class SaveRoiRequest(BaseModel):
    polygon: list

class SaveProfileRequest(BaseModel):
    name: str
    description: Optional[str] = ""
    polygon: list
    set_active: Optional[bool] = True

class SetActiveProfileRequest(BaseModel):
    name: str

@app.get("/api/roi")
def get_roi():
    """Returns active ROI and all saved scene/camera profiles."""
    data = load_roi_profiles_data()
    active_name = data.get("active_profile", "")
    profiles = data.get("profiles", {})
    active_poly = None
    if active_name in profiles:
        active_poly = profiles[active_name].get("polygon_normalized")
    elif profiles:
        first_key = list(profiles.keys())[0]
        active_poly = profiles[first_key].get("polygon_normalized")
        active_name = first_key
    
    return {
        "active_profile": active_name,
        "profiles": profiles,
        "crossing_zone_roi": {
            "polygon_normalized": active_poly or [[0.16, 0.54], [0.82, 0.64], [0.92, 0.89], [0.06, 0.85]]
        }
    }

@app.post("/api/save_roi")
def save_roi(req: SaveRoiRequest):
    """Backwards-compatible endpoint for simple ROI updates."""
    poly = req.polygon
    data = load_roi_profiles_data()
    active_name = data.get("active_profile", "Amrita Main Level-Crossing")
    if active_name not in data["profiles"]:
        data["profiles"][active_name] = {
            "name": active_name,
            "description": "Active Level Crossing ROI",
            "created_at": time.strftime("%Y-%m-%d %H:%M:%S")
        }
    data["profiles"][active_name]["polygon_normalized"] = poly
    save_roi_profiles_data(data)
    
    # Update active roi_config.json
    cfg = {}
    if os.path.exists(ROI_CONFIG_PATH):
        try:
            with open(ROI_CONFIG_PATH, "r") as f: cfg = json.load(f)
        except Exception: pass
    if "crossing_zone_roi" not in cfg:
        cfg["crossing_zone_roi"] = {}
    cfg["crossing_zone_roi"]["polygon_normalized"] = poly
    with open(ROI_CONFIG_PATH, "w") as f:
        json.dump(cfg, f, indent=2)

    controller.set_danger_roi(poly)
    video_manager.ROIS[video_manager.current_source_key] = poly
    controller.log_event("CONFIG_ROI", f"User updated ROI for profile '{active_name}' ({len(poly)} points)")
    return {"success": True, "active_profile": active_name, "polygon": poly}

@app.post("/api/roi/save_profile")
def save_profile(req: SaveProfileRequest):
    """Saves a named ROI profile and optionally activates it for the live system."""
    name = req.name.strip()
    if not name:
        return JSONResponse(status_code=400, content={"error": "Profile name is required."})
    
    data = load_roi_profiles_data()
    data["profiles"][name] = {
        "name": name,
        "description": req.description or f"Scene ROI configured at {time.strftime('%Y-%m-%d %H:%M')}",
        "polygon_normalized": req.polygon,
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S")
    }
    
    if req.set_active:
        data["active_profile"] = name
        # Sync to roi_config.json
        cfg = {}
        if os.path.exists(ROI_CONFIG_PATH):
            try:
                with open(ROI_CONFIG_PATH, "r") as f: cfg = json.load(f)
            except Exception: pass
        if "crossing_zone_roi" not in cfg:
            cfg["crossing_zone_roi"] = {}
        cfg["crossing_zone_roi"]["polygon_normalized"] = req.polygon
        with open(ROI_CONFIG_PATH, "w") as f:
            json.dump(cfg, f, indent=2)

        controller.set_danger_roi(req.polygon)
        video_manager.ROIS[video_manager.current_source_key] = req.polygon
        controller.log_event("CONFIG_ROI", f"Activated new ROI profile '{name}'")
    
    save_roi_profiles_data(data)
    return {
        "success": True,
        "active_profile": data.get("active_profile"),
        "profiles": data.get("profiles")
    }

@app.post("/api/roi/set_active_profile")
def set_active_profile(req: SetActiveProfileRequest):
    """Activates an existing saved ROI profile for the live detection system."""
    data = load_roi_profiles_data()
    name = req.name.strip()
    if name not in data["profiles"]:
        return JSONResponse(status_code=404, content={"error": f"Profile '{name}' not found."})
    
    data["active_profile"] = name
    poly = data["profiles"][name]["polygon_normalized"]
    
    # Sync to roi_config.json
    cfg = {}
    if os.path.exists(ROI_CONFIG_PATH):
        try:
            with open(ROI_CONFIG_PATH, "r") as f: cfg = json.load(f)
        except Exception: pass
    if "crossing_zone_roi" not in cfg:
        cfg["crossing_zone_roi"] = {}
    cfg["crossing_zone_roi"]["polygon_normalized"] = poly
    with open(ROI_CONFIG_PATH, "w") as f:
        json.dump(cfg, f, indent=2)

    controller.set_danger_roi(poly)
    video_manager.ROIS[video_manager.current_source_key] = poly
    save_roi_profiles_data(data)
    controller.log_event("CONFIG_ROI", f"Switched active ROI to profile '{name}'")
    
    return {"success": True, "active_profile": name, "polygon": poly}

@app.delete("/api/roi/profile/{profile_name}")
def delete_profile(profile_name: str):
    """Deletes a saved ROI profile."""
    data = load_roi_profiles_data()
    if profile_name not in data["profiles"]:
        return JSONResponse(status_code=404, content={"error": "Profile not found."})
    
    if len(data["profiles"]) <= 1:
        return JSONResponse(status_code=400, content={"error": "Cannot delete the only remaining profile."})
    
    del data["profiles"][profile_name]
    if data["active_profile"] == profile_name:
        data["active_profile"] = list(data["profiles"].keys())[0]
        new_active_poly = data["profiles"][data["active_profile"]]["polygon_normalized"]
        controller.set_danger_roi(new_active_poly)
    
    save_roi_profiles_data(data)
    return {"success": True, "active_profile": data["active_profile"], "profiles": data["profiles"]}

@app.get("/api/roi/current_frame")
def get_current_frame():
    """Returns the current raw or annotated video frame as JPEG for direct ROI calibration."""
    frame = latest_telemetry.get("annotated_frame")
    if frame is None:
        # Fallback to reading 1 frame from active source
        src_info = video_manager.SOURCES.get(video_manager.current_source_key)
        if src_info and os.path.exists(src_info["path"]):
            if src_info["type"] == "image":
                frame = cv2.imread(src_info["path"])
            else:
                cap = cv2.VideoCapture(src_info["path"])
                ret, f = cap.read()
                cap.release()
                if ret: frame = f

    if frame is None:
        return JSONResponse(status_code=503, content={"error": "No camera frame currently available."})
    
    h, w = frame.shape[:2]
    if w > 1280:
        frame = cv2.resize(frame, (1280, int(h * (1280 / w))))
        
    ret, jpeg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
    if not ret:
        return JSONResponse(status_code=500, content={"error": "Failed to encode frame."})
    return Response(content=jpeg.tobytes(), media_type="image/jpeg")

@app.get("/api/roi/preset_samples")
def get_preset_samples():
    """Lists available test photos in the workspace for instant one-click ROI testing."""
    samples = [
        {
            "id": "tdy_intruder_crossing",
            "name": "Today: Student Walking on Tracks",
            "path": "tdy/WhatsApp Image 2026-10-25 at 20.44.33.jpeg",
            "description": "Student actively trespassing on track corridor while gate closed"
        },
        {
            "id": "tdy_bystanders_safe",
            "name": "Today: Crowd Waiting Safely at Barrier",
            "path": "tdy/WhatsApp Image 2026-10-25 at 20.44.33 (1).jpeg",
            "description": "5 students on cycles/bikes waiting behind closed boom barrier"
        },
        {
            "id": "tdy_sidewalk_safe",
            "name": "Today: Pedestrians on Sidewalk",
            "path": "tdy/WhatsApp Image 2026-10-25 at 20.44.30.jpeg",
            "description": "2 pedestrians standing safely on footpath by mountain view"
        },
        {
            "id": "tdy_far_person",
            "name": "Today: Far Track Crossing",
            "path": "tdy/WhatsApp Image 2026-10-25 at 20.44.32.jpeg",
            "description": "Person across the tracks near opposite gate"
        },
        {
            "id": "student_trespass",
            "name": "Actual Video: Student on Tracks (00:01)",
            "path": "saved_reviews/sample_frame_10.jpg",
            "description": "Student walking inside restricted zone with train approaching"
        },
        {
            "id": "student_safe",
            "name": "Actual Video: Student Safe on Roadway (00:05)",
            "path": "saved_reviews/sample_frame_120.jpg",
            "description": "Student has vacated tracks; bystander safe on pavement"
        },
        {
            "id": "train_crossing",
            "name": "Actual Video: Train Traversing (00:09)",
            "path": "saved_reviews/sample_frame_230.jpg",
            "description": "Train carriages covering tracks; gate locked closed"
        }
    ]
    available = [s for s in samples if os.path.exists(s["path"])]
    return {"samples": available}

@app.post("/api/roi/test_image")
async def test_roi_image(
    file: UploadFile = File(...),
    polygon: Optional[str] = Form(None),
    profile_name: Optional[str] = Form(None),
    gate_closed_override: Optional[str] = Form("closed")
):
    """
    Runs full Gate Detection + Train Tracking + Restricted Crossing Intrusion 
    on an uploaded photo using the specified or active ROI polygon.
    """
    contents = await file.read()
    nparr = np.frombuffer(contents, np.uint8)
    im = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    if im is None:
        return JSONResponse(status_code=400, content={"error": "Invalid image file."})

    h, w = im.shape[:2]
    max_w = 800 if controller.gate_detector.is_engine else 1280
    if w > max_w:
        im = cv2.resize(im, (max_w, int(h * (max_w / w))))
        h, w = im.shape[:2]

    # Resolve polygon
    poly = None
    if polygon:
        try:
            poly = json.loads(polygon)
        except Exception:
            poly = None
    if not poly and profile_name:
        data = load_roi_profiles_data()
        if profile_name in data["profiles"]:
            poly = data["profiles"][profile_name]["polygon_normalized"]
    if not poly:
        poly = controller.train_detector.danger_roi

    # Evaluate gate + train/trespass and measure inference time
    t0 = time.time()
    gate_res = controller.gate_detector.process_frame(im, is_static_image=True, draw=False)
    if gate_closed_override == "closed":
        is_gate_closed = True
    elif gate_closed_override == "open":
        is_gate_closed = False
    else:
        is_gate_closed = (gate_res["state"] == "CLOSED")

    # Temporarily set ROI on train_detector
    old_roi = controller.train_detector.danger_roi
    controller.train_detector.danger_roi = poly
    try:
        train_res = controller.train_detector.process_frame(im, is_gate_closed=is_gate_closed)
    finally:
        controller.train_detector.danger_roi = old_roi
    infer_ms = round((time.time() - t0) * 1000, 1)
    infer_fps = round(1000.0 / max(infer_ms, 1.0), 1)

    # Composite annotations (reuse train_res copy without extra full-frame copy)
    if "annotated_frame" in train_res and train_res["annotated_frame"] is not None:
        annotated = controller.gate_detector.draw_annotations(train_res["annotated_frame"], gate_res.get("gate_boxes", []))
    else:
        annotated = controller.gate_detector.draw_annotations(im.copy(), gate_res.get("gate_boxes", []))

    # Save to saved_reviews/ asynchronously so SD-card I/O never blocks HTTP response
    os.makedirs("saved_reviews", exist_ok=True)
    ts = time.strftime("%Y%m%d_%H%M%S")
    out_filename = f"ROI_Test_Result_{ts}.jpg"
    out_path = os.path.join("saved_reviews", out_filename)
    threading.Thread(target=cv2.imwrite, args=(out_path, annotated.copy()), daemon=True).start()

    # Encode to Base64 for instant preview
    ret, jpeg = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 75])
    b64_str = base64.b64encode(jpeg.tobytes()).decode("utf-8")

    # Generate human summary
    trespass = train_res["trespass_count"]
    persons_in_roi = train_res.get("persons_in_roi", trespass)
    train_det = train_res["train_detected"]
    em_level = train_res["emergency_level"]

    if trespass > 0 and train_det:
        summary = f"🚨 CRITICAL DANGER: {trespass} person(s) inside ROI while train approaching & gate CLOSED!"
    elif trespass > 0:
        summary = f"⚠️ WARNING: {trespass} person(s) inside ROI while gate is CLOSED!"
    elif train_det and is_gate_closed:
        summary = f"🚂 CAUTION: Train detected inbound. Gate CLOSED & crossing ROI is CLEAR."
    elif train_det and not is_gate_closed:
        summary = f"🚨 ALERT: Train detected while gate is {gate_res['state']}!"
    elif not is_gate_closed and persons_in_roi > 0:
        summary = f"🟢 SAFE (NO ISSUE): Gate is {gate_res['state']} — {persons_in_roi} student(s) crossing normally."
    elif is_gate_closed:
        summary = f"🟢 SAFE: Gate CLOSED & crossing ROI clear ({train_res['person_count']} bystander(s) outside)."
    else:
        summary = f"🟢 SAFE: Gate {gate_res['state']} & crossing clear."

    return {
        "success": True,
        "preview_base64": f"data:image/jpeg;base64,{b64_str}",
        "annotated_image_url": f"data:image/jpeg;base64,{b64_str}",
        "download_filename": out_filename,
        "download_url": f"/api/download_snapshot_file/{out_filename}",
        "summary": summary,
        "emergency_level": em_level,
        "trespass_count": trespass,
        "persons_in_roi": persons_in_roi,
        "person_count": train_res["person_count"],
        "voice_callout": train_res.get("voice_callout", ""),
        "trespasser_descriptions": train_res.get("trespasser_descriptions", []),
        "train_detected": train_det,
        "train_occupancy_ratio": train_res.get("train_occupancy_ratio", 0.0),
        "gate_state": gate_res["state"],
        "gate_confidence": gate_res.get("confidence", 0.0),
        "boom_angle": gate_res["angle"],
        "inference_ms": infer_ms,
        "fps": infer_fps,
        "is_gate_closed": is_gate_closed,
        "polygon_used": poly
    }

class TestPresetRequest(BaseModel):
    sample_id: str
    polygon: Optional[list] = None
    profile_name: Optional[str] = None
    gate_closed_override: Optional[str] = "closed"

@app.post("/api/roi/test_preset_sample")
def test_preset_sample(req: TestPresetRequest):
    """Runs instant ROI test against one of the pre-loaded workspace test photos."""
    sample_map = {
        "student_trespass": "saved_reviews/sample_frame_10.jpg",
        "student_safe": "saved_reviews/sample_frame_120.jpg",
        "train_crossing": "saved_reviews/sample_frame_230.jpg",
        "concept_trespass": "data/images/student_trespass_incoming_train.jpg"
    }
    img_path = sample_map.get(req.sample_id)
    if not img_path or not os.path.exists(img_path):
        return JSONResponse(status_code=404, content={"error": f"Sample '{req.sample_id}' not found."})

    im = cv2.imread(img_path)
    if im is None:
        return JSONResponse(status_code=500, content={"error": "Failed to read sample image."})

    h, w = im.shape[:2]
    poly = req.polygon
    if not poly and req.profile_name:
        data = load_roi_profiles_data()
        if req.profile_name in data["profiles"]:
            poly = data["profiles"][req.profile_name]["polygon_normalized"]
    if not poly:
        poly = controller.train_detector.danger_roi

    gate_res = controller.gate_detector.process_frame(im, is_static_image=True)
    if req.gate_closed_override == "closed":
        is_gate_closed = True
    elif req.gate_closed_override == "open":
        is_gate_closed = False
    else:
        is_gate_closed = (gate_res["state"] == "CLOSED")

    old_roi = controller.train_detector.danger_roi
    controller.train_detector.danger_roi = poly
    try:
        train_res = controller.train_detector.process_frame(im, is_gate_closed=is_gate_closed)
    finally:
        controller.train_detector.danger_roi = old_roi

    if "annotated_frame" in train_res and train_res["annotated_frame"] is not None:
        annotated = controller.gate_detector.draw_annotations(train_res["annotated_frame"].copy(), gate_res.get("gate_boxes", []))
    else:
        annotated = gate_res["annotated_frame"]

    os.makedirs("saved_reviews", exist_ok=True)
    ts = time.strftime("%Y%m%d_%H%M%S")
    out_filename = f"Preset_Test_{req.sample_id}_{ts}.jpg"
    out_path = os.path.join("saved_reviews", out_filename)
    cv2.imwrite(out_path, annotated)

    ret, jpeg = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 85])
    b64_str = base64.b64encode(jpeg.tobytes()).decode("utf-8")

    trespass = train_res["trespass_count"]
    train_det = train_res["train_detected"]
    em_level = train_res["emergency_level"]

    if trespass > 0 and train_det:
        summary = f"🚨 CRITICAL ALERT: {trespass} person(s) detected INSIDE ROI while train approaching!"
    elif trespass > 0:
        summary = f"⚠️ WARNING: {trespass} person(s) ground-footprint inside ROI with gate closed."
    elif train_det:
        summary = f"🚂 CAUTION: Train detected inbound. Crossing ROI is completely CLEAR."
    else:
        summary = f"🟢 SAFE: Crossing ROI clear. {train_res['person_count']} bystander(s) safely outside danger zone."

    return {
        "success": True,
        "preview_base64": f"data:image/jpeg;base64,{b64_str}",
        "annotated_image_url": f"data:image/jpeg;base64,{b64_str}",
        "download_filename": out_filename,
        "download_url": f"/api/download_snapshot_file/{out_filename}",
        "summary": summary,
        "emergency_level": em_level,
        "trespass_count": trespass,
        "person_count": train_res["person_count"],
        "train_detected": train_det,
        "train_occupancy_ratio": train_res.get("train_occupancy_ratio", 0.0),
        "gate_state": gate_res["state"],
        "boom_angle": gate_res["angle"],
        "is_gate_closed": is_gate_closed,
        "polygon_used": poly
    }

@app.get("/api/download_snapshot_file/{filename}")
def download_snapshot_file(filename: str):
    """Downloads an exported review photo or test result."""
    safe_name = os.path.basename(filename)
    filepath = os.path.join("saved_reviews", safe_name)
    if not os.path.exists(filepath):
        return Response(content=b"Snapshot file not found", status_code=404)
    return FileResponse(
        filepath,
        media_type="image/jpeg",
        filename=safe_name,
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'}
    )

from dynamic_rail_tracker import DynamicRailTracker
import base64
from fastapi.responses import FileResponse

# Lazy-load DynamicRailTracker only when /mobile is used (saves ~500 MB RAM on Jetson Nano)
dynamic_tracker = None

def get_dynamic_tracker():
    global dynamic_tracker
    if dynamic_tracker is None:
        dynamic_tracker = DynamicRailTracker()
    return dynamic_tracker

class MobileFrameRequest(BaseModel):
    image_base64: str

@app.get("/mobile")
def get_mobile_page():
    return FileResponse("static/mobile.html")

@app.get("/demo")
def get_demo_page():
    return FileResponse("static/demo.html")

@app.post("/api/process_mobile_frame")
def process_mobile_frame(req: MobileFrameRequest):
    try:
        header, encoded = req.image_base64.split(",", 1) if "," in req.image_base64 else ("", req.image_base64)
        img_bytes = base64.b64decode(encoded)
        nparr = np.frombuffer(img_bytes, np.uint8)
        frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        if frame is None:
            return {"error": "Invalid frame data"}
            
        res = get_dynamic_tracker().process_frame(frame)
        
        _, buffer = cv2.imencode(".jpg", res["annotated_frame"], [cv2.IMWRITE_JPEG_QUALITY, 75])
        res_b64 = base64.b64encode(buffer).decode("utf-8")
        
        return {
            "emergency": res["emergency"],
            "person_count": res["person_count"],
            "trespass_count": res["trespass_count"],
            "train_count": res["train_count"],
            "annotated_frame": f"data:image/jpeg;base64,{res_b64}"
        }
    except Exception as e:
        return {"error": str(e)}

# Mount static web UI
os.makedirs("static", exist_ok=True)
app.mount("/", StaticFiles(directory="static", html=True), name="static")

if __name__ == "__main__":
    import uvicorn
    print("\n" + "="*60)
    print("AMRITA RAILWAY CROSSING SAFETY SYSTEM MVP READY!")
    print("Dashboard available at:  http://127.0.0.1:8000")
    print("Mobile / Drone Tracker: http://10.12.146.155:8000/mobile")
    print("="*60 + "\n")
    uvicorn.run(app, host="0.0.0.0", port=8000)
