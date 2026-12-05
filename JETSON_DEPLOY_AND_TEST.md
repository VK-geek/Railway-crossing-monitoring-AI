# Jetson Nano Deployment & Testing Guide
## Amrita Railway Crossing Safety System (`Railway-crossing-monitoring-AI`)

This document contains everything needed to clone, set up, run, and test the system on an **NVIDIA Jetson Nano** using the curated photos and videos included in [`test_media/`](test_media/).

---

## 1. Clone the Repository on Jetson Nano

Open a terminal on the Jetson Nano and run:

```bash
git clone https://github.com/VK-geek/Railway-crossing-monitoring-AI.git
cd Railway-crossing-monitoring-AI
```

*(When prompted for credentials on a private repo, enter your GitHub username and your GitHub Personal Access Token as the password.)*

---

## 2. Install Dependencies (Preserve Jetson CUDA)

> **Important:** Do **not** let `pip` overwrite Jetson's pre-installed CUDA `torch` or `opencv` with CPU-only wheels.

```bash
# 1. Verify Jetson CUDA PyTorch & OpenCV
python3 -c "import torch, cv2; print('CUDA:', torch.cuda.is_available(), '| OpenCV:', cv2.__version__)"

# 2. Install ffmpeg (required for MP4 video export)
sudo apt-get update && sudo apt-get install -y ffmpeg

# 3. Install FastAPI server dependencies
pip3 install fastapi uvicorn python-multipart pydantic requests numpy

# 4. Install Ultralytics WITHOUT overwriting Jetson PyTorch
pip3 install ultralytics --no-deps
pip3 install pyyaml matplotlib pandas scipy tqdm psutil py-cpuinfo
```

### Model Weights (`yolov8n.pt` + `fine_tuned_gate_yolov8.pt`)
* `fine_tuned_gate_yolov8.pt` is already included in this repository.
* `yolov8n.pt` will **auto-download** on first run if the Jetson has internet access.
* **If running offline:** Copy `yolov8n.pt` from your laptop over USB or `scp`:
  ```powershell
  scp C:\Vishal\gate\yolov8n.pt <jetson_user>@<jetson_ip>:~/Railway-crossing-monitoring-AI/
  ```

---

## 3. Start the AI Server on Jetson

```bash
# Optional: Switch Jetson to maximum performance mode
sudo nvpmodel -m 0
sudo jetson_clocks

# Start the FastAPI server
python3 server.py
```

Check your Jetson's IP address (`hostname -I`), then open any browser (on the Jetson or on your laptop on the same network):
* **Dedicated Angle & ROI Image Demo**: `http://<JETSON_IP>:8000/demo`
* **Main CCTV Dashboard & Video Tester**: `http://<JETSON_IP>:8000`
* **Mobile / Drone Tracker**: `http://<JETSON_IP>:8000/mobile`

*(If browsing directly on the Jetson desktop, use `http://127.0.0.1:8000/demo` and `http://127.0.0.1:8000`.)*

---

## 4. Testing With Photos (`/demo`)

Open **`http://<JETSON_IP>:8000/demo`** and test the 5 curated photos in `test_media/photos/`:

| Test Photo | How to Test | Expected Result |
| :--- | :--- | :--- |
| **`01_closed_trespass_blue_shirt.jpg`** | Select **`Amrita Ground Entrance (Today's Cam)`** (or click 4 corners around the tracks) → click **Test Image** | **Gate: `CLOSED` (4°)** • **In ROI: `1`** • **⚠️ WARNING: Student on closed tracks**<br/>🔊 PA Voice: *"Attention! Gate is closed. Person in the blue shirt in the middle of the tracks, please step back immediately!"* |
| **`02_closed_bystanders_safe.jpg`** | Draw/select ROI over the track bed (excluding the footpath/auto) → click **Test Image** | **Gate: `CLOSED` (4°)** • **In ROI: `0`** • **🟢 SAFE: Crossing clear** (bystanders & auto driver stay green) |
| **`03_closed_clear.jpg`** | Same roadway ROI → click **Test Image** | **Gate: `CLOSED` (4°)** • **Persons: `0`** • **🟢 SAFE: Crossing clear** |
| **`04_closed_ballast_angle.jpg`** | Click **`Draw New ROI (4 Points)`** to trace the oblique track bed from this side angle → click **Test Image** | **Gate: `CLOSED`** • Demonstrates multi-angle ROI calibration |
| **`05_open_students_uniform.jpg`** | Same roadway ROI (`Auto-Detect Gate`) → click **Test Image** | **Gate: `OPEN` (75°)** • **In ROI: `2`** • **Trespass: `0`** • **🟢 SAFE (NO ISSUE): Gate is OPEN — 2 student(s) crossing normally** |

---

## 5. Testing With Videos (`/`)

Open **`http://<JETSON_IP>:8000`** (Main Dashboard):

1. Click or drag-and-drop a video from `test_media/videos/` into the **Upload** box:
   * **`01_train_approaching_crossing.mp4`** *(Full FSM + Occlusion Test)*:
     * **00:00–00:04**: Student inside red ROI with train approaching → 🚨 **`EMERGENCY_TRESPASS`** (Red HUD banner).
     * **00:05**: Student's feet leave the red ROI → instantly downgrades to ⚠️ **`TRAIN_APPROACHING`** (Amber caution).
     * **00:08+**: Train blocks the gate arm → **Occlusion Lock** keeps gate **`CLOSED`** instead of flipping to `OPEN`.
   * **`02_college_crossing_clip.mp4`**:
     * Real Amrita college crossing clip for live gate + pedestrian stream testing.
2. **Calibrate ROI (if needed):** Click **`📐 Quick ROI`** to drag `P1–P4` on the live video feed and click **`✓ Save ROI`**.
3. **Export Proof Media:** Click **`📸 Save Clean Photo`** or **`🎬 Export Full Video`** to save annotated results into `saved_reviews/`.

---

## 6. Quick Troubleshooting on Jetson

* **Slow FPS on Video?** Ensure `sudo nvpmodel -m 0` and `sudo jetson_clocks` are active, and verify `torch.cuda.is_available()` is `True`.
* **Browser has no voice / audio?** Make sure **`🔊 Alert Beep: ON`** is enabled in `/demo` and click anywhere on the page once (browsers block audio autoplay until the first user click).
* **`ffmpeg` export error?** Run `sudo apt-get install -y ffmpeg` and restart `python3 server.py`.
