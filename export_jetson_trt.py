"""
Jetson Nano TensorRT FP16 Export Utility.
Run on the Jetson Nano inside the Ultralytics container to build .engine files:
    python3 export_jetson_trt.py

Once .engine files exist next to the .pt weights, GateDetector and
TrainAndTrespassDetector automatically load them instead of .pt.
"""

import os
from ultralytics import YOLO

IMGSZ = int(os.getenv("TRT_IMGSZ", "416"))
MODELS = ["fine_tuned_gate_yolov8.pt", "yolov8n.pt"]


def export_all():
    for pt_path in MODELS:
        if not os.path.exists(pt_path):
            print(f"[SKIP] {pt_path} not found.")
            continue
        engine_path = os.path.splitext(pt_path)[0] + ".engine"
        if os.path.exists(engine_path):
            print(f"[OK] {engine_path} already exists.")
            continue
        print(f"[EXPORT] Building FP16 TensorRT engine for {pt_path} (imgsz={IMGSZ})...")
        model = YOLO(pt_path)
        model.export(format="engine", imgsz=IMGSZ, half=True, device=0)
        print(f"[DONE] Created {engine_path}")


if __name__ == "__main__":
    export_all()
