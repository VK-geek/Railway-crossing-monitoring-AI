"""
Test GateDetector on real-world sample images and video clips
"""

import cv2
import glob
import os
from gate_detector import GateDetector

def test_images():
    print("=== Testing on Downloaded Images ===")
    detector = GateDetector()
    os.makedirs("output_tests", exist_ok=True)
    
    for img_path in sorted(glob.glob("data/images/*.jpg")):
        img = cv2.imread(img_path)
        if img is None:
            continue
        # Resize to standard width for consistent processing
        h, w = img.shape[:2]
        proc_w = 960
        proc_h = int(h * (proc_w / w))
        resized = cv2.resize(img, (proc_w, proc_h))

        result = detector.process_frame(resized)
        out_name = os.path.join("output_tests", f"res_{os.path.basename(img_path)}")
        cv2.imwrite(out_name, result["annotated_frame"])
        print(f"{os.path.basename(img_path)} -> State: {result['state']:<8} | Angle: {result['angle']:>5.1f}° | Conf: {result['confidence']*100:.0f}% -> Saved {out_name}")

def test_video(video_path: str, max_frames: int = 200, step: int = 10):
    print(f"\n=== Testing on Video: {video_path} ===")
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print(f"Could not open {video_path}")
        return
    
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    print(f"Video FPS: {fps}, Total Frames: {total}, Duration: {total/fps:.1f}s")
    
    detector = GateDetector(buffer_size=5)
    frame_idx = 0
    state_counts = {}
    
    while frame_idx < min(total, max_frames):
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
        ret, frame = cap.read()
        if not ret:
            break
        
        # Resize if large
        h, w = frame.shape[:2]
        if w > 800:
            frame = cv2.resize(frame, (800, int(h * (800 / w))))
            
        res = detector.process_frame(frame)
        st = res["state"]
        state_counts[st] = state_counts.get(st, 0) + 1
        
        sec = frame_idx / fps
        if frame_idx % (step * 5) == 0:
            print(f"  [{sec:>5.1f}s] Frame {frame_idx:>4d} -> State: {st:<8} | Angle: {res['angle']:>5.1f}° | Conf: {res['confidence']*100:.0f}%")
        
        frame_idx += step
        
    cap.release()
    print("Summary State Distribution:", state_counts)

if __name__ == "__main__":
    test_images()
    if os.path.exists("data/videos/barrier_opening.ogv"):
        test_video("data/videos/barrier_opening.ogv", max_frames=450, step=15)
    if os.path.exists("data/videos/barrier_oberhaun.ogv"):
        test_video("data/videos/barrier_oberhaun.ogv", max_frames=1200, step=30)
