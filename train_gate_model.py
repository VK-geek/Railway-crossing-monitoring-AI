"""
Fine-tune YOLOv8 on Railway Crossing Gate Dataset (VIT College Roboflow v5)
Trains on 370 real-world Indian railway level crossing images
"""

from ultralytics import YOLO
import time

print("="*60)
print("TRAINING YOLOV8 ON ROBFLOW RAILWAY CROSSING GATE DATASET")
print("Intel Core i7-14650HX (High-Performance Multi-Core)")
print("="*60)

model = YOLO("yolov8n.pt")

results = model.train(
    data="dataset_gate/data.yaml",
    epochs=10,
    imgsz=416,
    batch=8,
    workers=2,
    device="cpu",
    project="runs/gate_model",
    name="yolov8_railway_gate",
    exist_ok=True,
    verbose=True
)

print("\n" + "="*60)
print("TRAINING FINISHED!")
print("Best model saved to: runs/gate_model/yolov8_railway_gate/weights/best.pt")
print("="*60)
