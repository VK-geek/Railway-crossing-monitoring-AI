import cv2
import json
import os
from system_controller import CrossingSystemController

ctrl = CrossingSystemController()

tests = [
    ("Monsoon_Intruder", "Monsoon Train Crossing in the Hills.png"),
    ("Misty_Clear_Tracks", "Misty Railway Crossing with Approaching Train.png"),
    ("Sample_Gate_Closed", "data/images/sample_gate_1.jpg"),
    ("Bustling_Green_Open_Gate", "data/uploads/Bustling_Green_Railway_Crossing.png"),
    ("Tropical_Open_Gate", "data/uploads/Tropical_Railway_Crossing_with_Waiting_Motorbikes.png"),
    ("Sample_Gate_Open", "data/images/sample_gate_3.jpg")
]

for label, img_path in tests:
    if not os.path.exists(img_path):
        print(f"[-] {label}: Image not found: {img_path}")
        continue
    frame = cv2.imread(img_path)
    h, w = frame.shape[:2]
    if w > 800:
        frame = cv2.resize(frame, (800, int(h * (800 / w))))
    
    # Simulate gate closed / track watch mode for the train images
    if "Monsoon" in label or "Misty" in label:
        ctrl.current_state = CrossingSystemController.STATE_TRACK_WATCH

    res = ctrl.process_frame(frame, is_static_image=True)
    out_name = f"test_out_{label}.jpg"
    cv2.imwrite(out_name, res["annotated_frame"])
    print(f"[+] {label}:")
    print(f"    System State: {res['system_state']}")
    print(f"    Gate State:   {res['gate_state']}")
    print(f"    Train:        {res['train_detected']}")
    print(f"    Trespassers:  {res['trespass_count']}")
    print(f"    Alert Active: {res['alert_active']}")
    print(f"    Alert Msg:    {res['alert_message']}")
    print(f"    Saved Output: {out_name}\n")
