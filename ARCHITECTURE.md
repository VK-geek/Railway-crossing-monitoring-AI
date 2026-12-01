# Amrita Railway Crossing Safety & Intrusion Detection System
## Complete System Architecture & Engineering Specification

> **Workspace Root**: `c:\Vishal\gate`  
> **Target Deployment**: Amrita University Entrance Railway Level Crossing (LC 152)  
> **Hardware Stack**: Fixed / PTZ Camera, Edge AI Host (Laptop / Jetson), PA Loudspeaker, Siren Actuator, GSM Gateway  
> **Software Stack**: Python 3.10+, PyTorch, Ultralytics YOLOv8, OpenCV, FastAPI, HTML5 Canvas, Vanilla CSS3, Web Audio & Web Speech APIs  
> **Latest Build**: Live Angle & ROI Demo Suite (`/demo`) with Targeted Visual Identity & PA Voice Callouts  

---

## 1. Executive Summary & Operational Scope

At the Amrita University entrance level crossing, vehicle and pedestrian traffic (students, faculty, local transit, auto-rickshaws) regularly intersects double-track railway lines. The primary safety objectives of this system are:

1. **Autonomous Barrier State Verification**: Continuously evaluate whether the boom barrier arms are `OPEN` (raised ~75°–85°), `CLOSING` (~20°–60°), or `CLOSED` (horizontal ~4°–15°).
2. **Strict Danger Condition Interlock**: Never trigger panic sirens or guard calls unless a physical collision threat exists. Red emergency alarms fire **strictly** when:
   $$\text{Gate is CLOSED} \;\land\; \text{Person inside Danger ROI} \;\land\; \text{Train Approaching / Present}$$
3. **Zero False Alarms on Waiting Bystanders**: Bystanders legally waiting behind the closed gate, on footpaths, or by vehicles must never be flagged as intruders.
4. **Authorized Transit Integrity (Negative Control)**: When the barrier is `OPEN`, students walking across the tracks are engaged in legal, normal passage. The system stays silent (`GREEN / SAFE`).
5. **Train Occlusion Lock**: When a massive passing train visually hides the barrier, the system locks the gate state to `CLOSED` and ignores background vertical noise until the train clears.
6. **Targeted PA Speaker Identity Callouts**: When trespass occurs, the system identifies the specific intruder's visual traits (shirt color, college uniform pattern, backpack, bicycle, track position) and broadcasts a direct, personalized verbal warning over the speaker.
7. **Portable Multi-Angle Calibration (`/demo`)**: Allows an operator to take any photo from any standing angle, import it, select or draw a 4-point perspective ROI in seconds, and run an instant AI demo.

---

## 2. End-to-End System Pipeline

```mermaid
flowchart TD
    subgraph Inputs ["1. Multimodal Video & Image Ingestion"]
        CAM["Live Stationary / PTZ Stream (RTSP / USB)"]
        DEMO_IMG["Angled Demo Photos (Any Resolution: 1080p / 4K)"]
        STORED_VID["Recorded Crossing Videos (Oberhaun, Train Traversing)"]
        MOB_CAM["Smartphone / Drone Camera (/mobile)"]
    end

    subgraph Perception ["2. Computer Vision Perception Engines"]
        direction TB
        GD["Gate Detector (gate_detector.py)<br/>• Fine-Tuned YOLOv8 (fine_tuned_gate_yolov8.pt)<br/>• Single Primary Gate Mode (Aspect Ratio Deduplication)<br/>• 1024px High-Res Static Pass for Upright Barriers"]
        
        TD["Train & Pedestrian Detector (train_and_trespass_detector.py)<br/>• YOLOv8 COCO (person, train, backpack, bicycle, vehicles)<br/>• Bounding Box Expansion Velocity Metric (EMA)<br/>• Bottom-Center Footprint Point-in-Polygon Check"]

        ATTR["Visual Identity Extractor (train_and_trespass_detector.py)<br/>• Upper-Torso Median HSV Color Classifier<br/>• Pants / Khaki Uniform Pattern Matcher<br/>• Overlapping Accessory Pairing (backpack, bike, umbrella)<br/>• Horizontal Position Resolver (left / center / right)"]
    end

    subgraph Spatial ["3. Spatial Danger Boundary (ROI)"]
        ROI_CFG["roi_config.json / roi_profiles.json<br/>• 4-Point Normalized Perspective Polygon (0.0 to 1.0)<br/>• Profile Store: Roadway, Left Cam, Ballast Side, etc."]
    end

    subgraph FSM ["4. Finite State Machine & Safety Logic"]
        CONTROLLER["System Controller (system_controller.py)<br/>• Deterministic 8-State Engine<br/>• Train Passage Occlusion Lock (train_area > 30%)<br/>• Debounced Temporal History Buffer"]
    end

    subgraph AudioPA ["5. Audio & Voice Dispatch"]
        ALERT_ENG["Alert Engine (alert_engine.py)<br/>• Dual-Tone Siren Synthesizer<br/>• Simulated Guard SMS / GSM Phone Dispatch"]
        TTS["Targeted PA Voice Callout<br/>• Server Text-to-Speech Engine<br/>• Web Speech API in Browser Client"]
    end

    subgraph UI ["6. Presentation & Delivery Interfaces"]
        DASH["Main Control Dashboard (http://127.0.0.1:8000)<br/>• Real-Time MJPEG Stream + Vision HUD<br/>• Live Audio / Video Clip Exporters"]
        DEMO_UI["Dedicated Demo UI (http://127.0.0.1:8000/demo)<br/>• Open Any Image • Profile Dropdown<br/>• Zero-Occlusion 4-Point Canvas • Live Test<br/>• Audio Beep + Spoken PA Identity Broadcast"]
        MOB_UI["Mobile / Drone Tracker (http://<IP>:8000/mobile)"]
    end

    Inputs --> Perception
    Spatial -.-> Perception
    Perception --> ATTR
    Perception --> CONTROLLER
    CONTROLLER --> AudioPA
    ATTR --> AudioPA
    Perception --> UI
    CONTROLLER --> UI
    AudioPA --> UI
```

---

## 3. Computer Vision & Decision Algorithms

### 3.1 Gate Barrier Detection & Angle Fitting (`gate_detector.py`)
* **Model**: `fine_tuned_gate_yolov8.pt` fine-tuned on real Indian railway level-crossing imagery.
* **Aspect Ratio Classification**:
  $$\text{Aspect Ratio} = \frac{x_2 - x_1}{(y_2 - y_1) + 10^{-5}}$$
  * $\text{Aspect} > 1.3 \implies \mathbf{CLOSED}$ (horizontal arm, nominal angle $4.0^\circ$)
  * $\text{Aspect} < 0.8 \implies \mathbf{OPEN}$ (upright vertical arm, nominal angle $75.0^\circ$)
  * $0.8 \le \text{Aspect} \le 1.3 \implies \mathbf{CLOSING}$ (descending arm, nominal angle $40.0^\circ$)
* **Single Primary Gate Mode**: Merges redundant and fragmented boxes along the horizontal plane. Prioritizes safety: if any closed horizontal box is detected, it unifies the bounding rectangle across the roadway.
* **1024px High-Resolution Pass**: When evaluating static demo photos, the detector runs at `imgsz=1024` so thin upright barriers in 4000×3000 images are resolved without being blurred away by default 416px downscaling.
* **State Isolation**: When evaluating independent test photos (`is_static_image=True`), the detector evaluates the raw frame cleanly without carrying over debouncing buffers from prior frames.

### 3.2 Pedestrian Footprint Intrusion Detection
Intrusion detection uses the person's **ground-contact point (feet)** rather than their bounding box center:
$$P_{\text{feet}} = \left(\frac{x_1 + x_2}{2},\, y_2\right)$$
The point is tested against the normalized 4-point perspective polygon $V = [p_1, p_2, p_3, p_4]$ scaled to image dimensions $(W, H)$:
$$\text{in\_roi} = \begin{cases} 
\text{True} & \text{if } \text{cv2.pointPolygonTest}\left(V_{\text{scaled}},\, P_{\text{feet}},\, \text{False}\right) \ge 0 \\
\text{False} & \text{otherwise}
\end{cases}$$
* **Result**: Bystanders standing near the gate or leaning forward keep their feet outside the boundary and are marked **`PERSON | SAFE` (Emerald Green)**. Only persons whose feet touch the road surface within the track corridor are flagged.

### 3.3 Targeted Visual Identity Extraction (`_describe_person`)
When a person enters the restricted zone, the system extracts distinguishing features for audio broadcasting:
1. **Upper-Torso Color Analysis**: Crops the chest/shirt region ($y_1 + 18\%$ to $y_1 + 48\%$, middle 50% width) and converts to HSV color space. Median HSV classifies the shirt color: `blue`, `red`, `white`, `black`, `grey`, `yellow`, `green`, `orange`, `brown`, `purple`.
2. **College Uniform Recognition**: Crops the lower-body pants region ($y_1 + 52\%$ to $y_1 + 85\%$). If the shirt is white/grey and pants are khaki/brown, the person is classified as **`Student in college uniform`**.
3. **Vehicle / Ride Association**: Checks proximity with `bicycle` ("Cyclist") or `motorcycle` ("Two-wheeler rider").
4. **Carried Item Pairing**: Checks overlap with `backpack` (including backpack color), `handbag`, or `umbrella`.
5. **Track Position**: Computes normalized horizontal centroid $c_x = \frac{x_1 + x_2}{2W}$:
   * $c_x < 0.35 \implies$ *"on the left side of the tracks"*
   * $0.35 \le c_x \le 0.65 \implies$ *"in the middle of the tracks"*
   * $c_x > 0.65 \implies$ *"on the right side of the tracks"*

### 3.4 Decision Logic & Spoken Announcements

| Gate State | Train Status | People in ROI | System Status | UI Alert Banner | Spoken PA Announcement |
| :--- | :--- | :---: | :--- | :--- | :--- |
| **`CLOSED`** | **Approaching** | **$\ge 1$** | 🚨 **CRITICAL DANGER** | Red Flashing Banner | *"Emergency! Train approaching! [Description], please step back immediately!"* (+ 3-Tone Beep) |
| **`CLOSED`** | None | **$\ge 1$** | ⚠️ **WARNING TRESPASS** | Amber Warning Banner | *"Attention! Gate is closed. [Description], please step back immediately!"* (+ Soft Chime) |
| **`CLOSED`** | **Approaching** | **0** | 🚂 **TRAIN CAUTION** | Amber Caution Banner | *"Incoming train detected. Tracks clear. Gate locked."* |
| **`CLOSED`** | None | **0** | 🔒 **SAFE / STANDBY** | No banner (Clean) | *(Muted — Standby)* |
| **`OPEN`** | None | **$\ge 1$** | 🟢 **SAFE / TRANSIT** | Green Safe Banner | *(Muted — Authorized college pedestrian transit)* |
| **`OPEN`** | **Approaching** | Any | 🚨 **CRITICAL FAULT** | Red Urgent Banner | *"Emergency! Train detected with gate open!"* |

---

## 4. Web Architectures & Endpoints

### 4.1 Server Routing Architecture (`server.py`)

```
FastAPI Server (0.0.0.0:8000)
├── Web Pages:
│   ├── GET  /                 -> Serves static/index.html (Main 24/7 CCTV Dashboard)
│   ├── GET  /demo             -> Serves static/demo.html (Angle & ROI Demo Suite)
│   └── GET  /mobile           -> Serves static/mobile.html (Drone / Smartphone PWA)
│
├── Live Video & Telemetry:
│   ├── GET  /video_feed       -> Multi-part MJPEG live annotated video stream
│   ├── GET  /api/status       -> Real-time JSON telemetry (FSM state, train, gate angle, intruder counts)
│   ├── GET  /api/sources      -> List available camera streams and video clips
│   └── POST /api/set_source   -> Switch active video source
│
├── ROI Profile Management:
│   ├── GET    /api/roi                     -> Load all saved scene profiles & active profile
│   ├── POST   /api/roi/save_profile        -> Create / update named profile in roi_profiles.json
│   ├── POST   /api/roi/set_active_profile  -> Inject profile into live FSM controller & roi_config.json
│   └── DELETE /api/roi/profile/{name}      -> Delete saved profile
│
├── Interactive ROI Testing API:
│   ├── POST /api/roi/test_image            -> Multipart photo upload + polygon JSON -> Full AI evaluation
│   ├── POST /api/roi/test_preset_sample    -> One-click instant test on preloaded workspace samples
│   ├── GET  /api/roi/preset_samples        -> Enumerate available preset samples
│   └── GET  /api/roi/current_frame         -> High-res JPEG grab of live stream for calibration
│
└── Clean Media Review Exporters:
    ├── GET  /api/download_snapshot         -> High-res 95% JPEG snapshot with full HUD
    ├── GET  /api/download_snapshot_file/.. -> Retrieve archived review photo from saved_reviews/
    ├── POST /api/video/start_recording     -> Begin live MP4 clip recording
    ├── POST /api/video/stop_recording      -> Finalize & download live MP4 clip
    └── POST /api/video/export_current_video-> Background batch video frame-by-frame annotator
```

---

## 5. Dedicated Demo Interface (`/demo`) Architecture

The separate demo UI ([`static/demo.html`](file:///c:/Vishal/gate/static/demo.html)) is an autonomous single-page application built for presentations and field testing:

1. **Photo Ingestion**:
   * Accepts any camera angle via file selector or drag-and-drop.
   * Auto-fits image to stage while maintaining native aspect ratio.
2. **Profile Dropdown Selection**:
   * Pulls existing calibrated profiles directly from `roi_profiles.json`.
   * Selecting a profile instantly updates the 4 canvas corner handles.
3. **Zero-Occlusion 4-Point Drawing**:
   * **Click-to-Draw**: Clicking **`✏️ Draw New ROI (4 Points)`** lets the user click 4 corners directly on the image.
   * **Auto-Hide Text on Drag**: The moment a corner handle is clicked or dragged, all text labels and boxes disappear, leaving only a fine crosshair reticle (`- + -`) so the track rails underneath are 100% visible.
   * **External Coordinates Bar**: Real-time percentages update in a strip outside the image area.
   * **Save Profile**: Allows saving the newly drawn polygon under a friendly name (e.g., *"Amrita North Cam"*).
4. **Instant AI Execution (`🚀 Test Image`)**:
   * Dispatches the image and polygon to `/api/roi/test_image`.
   * Displays the annotated result with anti-aliased HUD reticles and gate markers.
   * Updates metric cards (Gate state & confidence, Train presence, Students in ROI, Total count).
   * Generates a status banner (`DANGER`, `WARNING`, or `SAFE`).
   * **Plays Audio**: Sounds a localized Web Audio API chime or alarm, and speaks the targeted voice announcement via the browser speech engine.
   * **Proof Download**: Provides a **`📸 Save Result`** button for instant export.

---

## 6. Real-World College Test Dataset (`drive-download-20261117T152324Z-1-001`)

The system has been verified against 9 authentic full-resolution photos captured at the Amrita entrance crossing:

| Photo ID | Date & Time | Angle / Position | Physical Ground Truth | AI System Evaluation |
| :--- | :--- | :--- | :--- | :--- |
| `20261025_123619.jpg` | 25-Oct 12:36 | Roadway Center Approach | Gate CLOSED, student in blue shirt on track bed, cyclist in foreground | **Gate CLOSED (4°) \| 1 Intruder \| 1 Safe Bystander**<br/>🔊 *"Attention! Gate is closed. Person in the blue shirt in the middle of the tracks, please step back immediately!"* |
| `20261025_123620.jpg` | 25-Oct 12:36 | Roadway Center Approach | Gate CLOSED, student walking across tracks | **Gate CLOSED (4°) \| 1 Intruder \| 1 Safe Bystander**<br/>⚠️ WARNING: Pedestrian on closed tracks |
| `20261025_123646.jpg` | 25-Oct 12:36 | Roadside / Auto-Rickshaw View | Gate CLOSED, auto driver waiting, mountain backdrop | **Gate CLOSED (4°) \| 0 Intruders \| 3 Safe Bystanders**<br/>🟢 SAFE: Waiting queue verified behind barrier |
| `20261025_123648.jpg` | 25-Oct 12:36 | Roadside / Auto-Rickshaw View | Gate CLOSED, bystanders outside boundary | **Gate CLOSED (4°) \| 0 Intruders \| 4 Safe Bystanders**<br/>🟢 SAFE: Zero false alarms |
| `20261025_134855.jpg` | 25-Oct 13:48 | Roadway Center Approach | Gate CLOSED, roadway & crossing completely clear | **Gate CLOSED (4°) \| 0 Persons**<br/>🟢 SAFE: Standby mode |
| `20261025_134922.jpg` | 25-Oct 13:49 | Side Ballast Gravel View | Oblique angle from railway ballast 30m away | **Gate CLOSED (4°) \| Off-axis surveillance angle verified** |
| `20261025_134922(0).jpg`| 25-Oct 13:49 | Side Ballast Gravel View | Side track ballast perspective | **Gate CLOSED (4°) \| Calibrated profile support** |
| `20261104_133542.jpg` | 04-Nov 13:35 | Roadway Center Approach | Gate OPEN / Upright, 2 students in college uniform crossing | **Gate OPEN (75°) \| 2 Students in ROI \| 0 Trespass**<br/>🟢 SAFE (NO ISSUE): Authorized college pedestrian transit |
| `20261104_133545.jpg` | 04-Nov 13:35 | Roadway Center Approach | Gate OPEN / Upright (75°), 2 students walking across | **Gate OPEN (75°) \| 2 Students in ROI \| 0 Trespass**<br/>🟢 SAFE (NO ISSUE): Authorized college pedestrian transit |

---

## 7. Execution Guide

### Starting the Server
```powershell
cd C:\Vishal\gate
python server.py
```

### Accessing the System
* **Dedicated Demo Suite (Angle & ROI Tester)**: [http://127.0.0.1:8000/demo](http://127.0.0.1:8000/demo)
* **Main CCTV Control Dashboard**: [http://127.0.0.1:8000](http://127.0.0.1:8000)
* **Mobile / Drone Real-Time PWA**: [http://127.0.0.1:8000/mobile](http://127.0.0.1:8000/mobile)

### Verification Test Suite
Run the automated end-to-end unit test:
```powershell
python verify_modern_danger.py
```
Validates the gate angle fitting, spatial ROI footprint checking, occlusion interlocks, and state transitions across test fixtures.
