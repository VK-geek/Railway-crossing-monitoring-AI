import cv2
import os
import time
import shutil
import numpy as np
from system_controller import CrossingSystemController

def process_user_video():
    input_path = os.path.abspath("data/uploads/user_train_approaching_video.mp4")
    out_dir = os.path.abspath("saved_reviews")
    os.makedirs(out_dir, exist_ok=True)
    
    out_name = "Clean_Annotated_Train_Approaching_Guarded_Crossing.mp4"
    out_path = os.path.join(out_dir, out_name)
    user_downloads_path = os.path.join(r"C:\Users\vishal krishnaa\Downloads", out_name)

    cap = cv2.VideoCapture(input_path)
    if not cap.isOpened():
        print(f"[ERROR] Could not open video at: {input_path}")
        return

    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    print(f"[*] Processing user video: {w}x{h} @ {fps} fps ({total_frames} frames)...")

    # Resize output to standard 800 width for crisp web & model performance
    target_w = 800
    target_h = int(h * (target_w / w))
    
    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    writer = cv2.VideoWriter(out_path, fourcc, fps, (target_w, target_h))

    ctrl = CrossingSystemController()
    frame_idx = 0
    t0 = time.time()
    
    sample_frames = {}

    while True:
        ret, frame = cap.read()
        if not ret:
            break
        
        frame_idx += 1
        resized_frame = cv2.resize(frame, (target_w, target_h))
        
        # Run full Crossing AI pipeline
        res = ctrl.process_frame(resized_frame, is_static_image=False)
        annotated = res.get("annotated_frame", resized_frame)
        
        writer.write(annotated)
        
        # Save snapshot samples at 10%, 50%, and 90% through video
        if frame_idx == 10 or frame_idx == (total_frames // 2) or frame_idx == (total_frames - 10):
            sample_name = f"sample_frame_{frame_idx}.jpg"
            sample_path = os.path.join(out_dir, sample_name)
            cv2.imwrite(sample_path, annotated)
            sample_frames[frame_idx] = sample_path

        if frame_idx % 30 == 0 or frame_idx == total_frames:
            pct = int((frame_idx / total_frames) * 100)
            elapsed = time.time() - t0
            speed = frame_idx / (elapsed + 1e-5)
            print(f"  -> Frame {frame_idx}/{total_frames} ({pct}%) | State: {res['gate_state']} | Train: {res['train_detected']} | Speed: {speed:.1f} fps")

    cap.release()
    writer.release()
    
    # Transcode to WhatsApp-compatible H.264
    from server import ensure_h264_whatsapp_compatible
    print("[*] Transcoding to WhatsApp-compatible H.264...")
    ensure_h264_whatsapp_compatible(out_path)

    # Copy to Downloads folder (both main name and WhatsApp name)
    whatsapp_downloads_path = os.path.join(r"C:\Users\vishal krishnaa\Downloads", "Amrita_Crossing_Demo_WhatsApp.mp4")
    try:
        shutil.copy2(out_path, user_downloads_path)
        shutil.copy2(out_path, whatsapp_downloads_path)
        print(f"[✓] Copied to Downloads: {user_downloads_path}")
        print(f"[✓] Copied to Downloads for WhatsApp: {whatsapp_downloads_path}")
    except Exception as e:
        print(f"[!] Warning copying to downloads: {e}")

    file_size_mb = os.path.getsize(out_path) / (1024 * 1024)
    print(f"\n[✓] Video processing complete!")
    print(f"    Saved Output: {out_path} ({file_size_mb:.2f} MB)")
    print(f"    Sample Frames: {list(sample_frames.keys())}")

if __name__ == "__main__":
    process_user_video()
