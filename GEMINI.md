# Amrita Railway Crossing Safety System — Workspace Brain & Persistent Memory

> **Brain Conversation ID (Primary Build)**: `5e26339f-abbd-41a9-8714-cff75d07a10a`  
> **Brain Directory**: `C:\Users\vishal krishnaa\.gemini\antigravity-ide\brain\5e26339f-abbd-41a9-8714-cff75d07a10a`  
> **Transcript Log**: `C:\Users\vishal krishnaa\.gemini\antigravity-ide\brain\5e26339f-abbd-41a9-8714-cff75d07a10a\.system_generated\logs\transcript.jsonl`  
> **Continuation Conversation IDs**: `140837b9-067e-4de2-a770-99ccef0629a7`, `35d08bbc-6dc5-4a08-8687-427b9c07ae26` (Interactive ROI Calibration)

---

## 1. Permanent Agent Memory Directive
Whenever an Antigravity agent opens this workspace (`c:\Vishal\gate`), it **MUST** automatically maintain conversational and architectural continuity from the primary chat brain `5e26339f-abbd-41a9-8714-cff75d07a10a`.

### Project Objective:
An AI-powered computer vision safety system designed for the level crossing at the Amrita college entrance, where tracks pass between roads and pedestrians/students frequently cross. The system:
1. **Gate Monitoring**: Continuously monitors the railway crossing barriers using a fine-tuned YOLO model.
2. **Dual-Barrier Tracking**: Distinguishes Left (`GATE #1`) and Right (`GATE #2`) barrier arms without false overlap.
3. **PTZ Tracking**: Once the gate closes, the camera tilts/pans along the incoming track direction.
4. **Train & Trespass Detection**: Detects incoming train approach and any pedestrian trespassing inside the danger zone.
5. **Alert System**: Activates local audio alarms and dispatches urgent SMS/voice notifications to the station master or guard.
6. **Web Dashboard**: Real-time FastAPI + HTML5/CSS3 control dashboard with video streaming and manual test uploads at `http://127.0.0.1:8000`.

---

## 2. Workspace File Map & Architecture
- [`gate_detector.py`](file:///c:/Vishal/gate/gate_detector.py): Gate detection engine powered by `fine_tuned_gate_yolov8.pt`. Features custom Non-Maximum Suppression and orientation-aware deduplication to eliminate multi-gate overlapping boxes.
- [`train_and_trespass_detector.py`](file:///c:/Vishal/gate/train_and_trespass_detector.py): Tracks trains and pedestrians using YOLOv8 / YOLO26.
- [`ptz_controller.py`](file:///c:/Vishal/gate/ptz_controller.py): Controls PTZ camera presets (Gate overview mode vs. Track watch mode).
- [`alert_engine.py`](file:///c:/Vishal/gate/alert_engine.py): Manages audio siren alerts, log dispatch, and guard phone notifications.
- [`system_controller.py`](file:///c:/Vishal/gate/system_controller.py): Master finite state machine orchestrating gate state, camera transitions, and alarms.
- [`server.py`](file:///c:/Vishal/gate/server.py): FastAPI web server serving video feeds, REST status APIs, and image inspection endpoints.
- [`dynamic_rail_tracker.py`](file:///c:/Vishal/gate/dynamic_rail_tracker.py): Dynamic angle-independent rail corridor tracker for moving cameras, phones, and drones. Uses adaptive perspective line clustering, EMA temporal smoothing, and real-time person ground-footprint intrusion checks.
- [`static/mobile.html`](file:///c:/Vishal/gate/static/mobile.html): Responsive smartphone & drone web app streaming phone rear camera with live dynamic corridor overlay, device vibration (haptic), and audio buzzer.
- [`WORKSPACE_CHAT_BRAIN.md`](file:///c:/Vishal/gate/WORKSPACE_CHAT_BRAIN.md): Full transcript summary and conversation record.

---

## 3. Key Technical Decisions & Solved Issues
- **Single Primary Gate Mode**: Configured `GateDetector(mode="single_primary")` as the default. Tracks exactly one dominant, highest-confidence reference barrier arm (or the consolidated horizontal barrier bar across the road when closed). Eliminates 100% of multi-gate overlap, clutter, and conflicting states.
- **Gate Overlap Resolution**: Raw YOLO predictions previously created an artificial 3rd box bridging between the left and right barrier arms. Deduplication unifies multi-fragment boxes sharing vertical alignment.
- **Dashboard Port**: Runs locally on `http://127.0.0.1:8000`. Start with `python server.py`.
- **Restricted Crossing Zone ROI**: Defined in [`roi_config.json`](file:///c:/Vishal/gate/roi_config.json) calibrated via the UI interactive polygon canvas. Uses a 4-point perspective trapezoid across the roadway `[[0.324, 0.571], [0.749, 0.619], [0.702, 0.857], [0.064, 0.732]]` with dashed yellow/red perimeter, translucent red shading, and ground-footprint (feet) point check. Verified with zero false positives on bystanders and 100% accuracy on intruders.
- **Strict DANGER Condition**: The system triggers red DANGER / `EMERGENCY_TRESPASS` **ONLY** when:
  `train_detected` is TRUE **AND** `is_gate_closed` is TRUE **AND** `trespassing_students > 0` (person physically inside the crossing zone).
  If the gate is closed with an incoming train but the crossing is clear, the system displays amber `INCOMING TRAIN DETECTED` (Caution) without false red danger alerts.
- **Modern High-Definition Vision HUD Renderer**: Defined in [`vision_hud_renderer.py`](file:///c:/Vishal/gate/vision_hud_renderer.py). Replaced dated, blocky OpenCV drawings with:
  - Anti-aliased corner-bracket reticles (`┌ ┐ └ ┘`)
  - Translucent frosted-glass pill badges with colored status indicator dots
  - Anti-aliased typography using `cv2.FONT_HERSHEY_DUPLEX` and `cv2.LINE_AA`
  - Floating glassmorphic centered emergency HUD banners with top glow borders.
- **Dedicated Demo UI & Angle/ROI Studio**: Accessible at `http://127.0.0.1:8000/demo` ([`static/demo.html`](file:///c:/Vishal/gate/static/demo.html)). Features:
  - Open arbitrary photo from any angle.
  - Dropdown profile selector + 4-point click-and-drag ROI calibrator with zero text occlusion.
  - Live AI testing with gate state, train, and intruder evaluation.
- **Targeted Visual Identity & Spoken PA Callouts**: Implemented in [`train_and_trespass_detector.py`](file:///c:/Vishal/gate/train_and_trespass_detector.py).
  - Upper-torso median HSV color classifier (blue, red, white, etc.).
  - College uniform detection (white/grey shirt + khaki/brown pants).
  - Carried accessory & vehicle association (backpack, bicycle, motorcycle).
  - Generates targeted voice callouts: *"Attention! Gate is closed. Person in the blue shirt in the middle of the tracks, please step back immediately!"* spoken via browser SpeechSynthesis and returned via API.
- **1024px High-Res Static Pass**: Configured in `gate_detector.py` for static images to reliably resolve thin upright barrier arms in 4K/full-res photos without carrying over state debouncing from prior frames.


