import cv2
import numpy as np
import torch
import threading
import time
import urllib3
import os
from datetime import datetime
from ultralytics import YOLO, YOLOWorld
from typing import Optional

from config import settings

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

def apply_nms(boxes, scores, iou_threshold: float = 0.25):
    keep = torch.ops.torchvision.nms(boxes, scores, iou_threshold)
    return keep

class TwoStageDetector:
    def __init__(self):
        import os

        os.environ["REQUESTS_CA_BUNDLE"] = ""
        os.environ["CURL_CA_BUNDLE"] = ""

        for path, label in [
            (settings.PERSON_MODEL_PATH, "Person model"),
            (settings.DETECTION_MODEL_PATH, "Detection model"),
            (settings.CLASSIFICATION_MODEL_PATH, "Classification model"),
        ]:
            if not os.path.exists(path):
                raise FileNotFoundError(f"{label} not found: {path}")

        print(f"[Model] Loading person model      : {settings.PERSON_MODEL_PATH}")
        print(f"[Model] Loading detection model   : {settings.DETECTION_MODEL_PATH}")
        print(f"[Model] Loading classification model: {settings.CLASSIFICATION_MODEL_PATH}")

        self.person_model = YOLOWorld(settings.PERSON_MODEL_PATH)
        self.person_model.set_classes(["person"])

        self.detection_model = YOLO(settings.DETECTION_MODEL_PATH)
        self.classification_model = YOLO(settings.CLASSIFICATION_MODEL_PATH)

        self.detection_classes = {0: "glasses"}
        self.class_mapping = {"glasses": ["non-safety-glasses", "safety-glasses"]}

    #  Core inference helpers
    def _crop_bbox(self, image: np.ndarray, bbox) -> np.ndarray:
        x1, y1, x2, y2 = map(int, bbox)
        return image[y1:y2, x1:x2]

    def _classify_crop(self, crop: np.ndarray, detected_class: str):
        results = self.classification_model(crop, verbose=False)
        probs = results[0].probs
        top1_idx = probs.top1
        top1_conf = probs.top1conf.item()
        predicted_class = results[0].names[top1_idx]

        relevant = self.class_mapping.get(detected_class, [])
        if relevant and predicted_class not in relevant:
            best_conf, best_class = 0.0, predicted_class
            for idx, conf in enumerate(probs.data):
                name = results[0].names[idx]
                if name in relevant and conf > best_conf:
                    best_conf = conf.item()
                    best_class = name
            if best_conf > 0:
                predicted_class, top1_conf = best_class, best_conf

        return predicted_class, top1_conf

    #  Main inference on a single frame (numpy array)
    def predict_frame(self, frame: np.ndarray) -> list[dict]:
        results_out: list[dict] = []

        # Stage 1 — person detection
        person_results = self.person_model(frame, conf=settings.PERSON_CONF)
        person_boxes = person_results[0].boxes

        for p_idx, p_box in enumerate(person_boxes):
            p_bbox = p_box.xyxy[0].cpu().numpy()
            p_conf = float(p_box.conf[0].cpu().numpy())
            p_class_name = self.person_model.names[int(p_box.cls[0])]

            if p_class_name.lower() == "forklift":
                results_out.append(
                    {
                        "type": "forklift",
                        "bbox": list(map(int, p_bbox)),
                        "confidence": p_conf,
                        "person_id": None,
                    }
                )
                continue

            # Crop person
            person_crop = self._crop_bbox(frame, p_bbox)
            if person_crop.size == 0:
                continue

            # Stage 2 — PPE detection inside crop
            ppe_res = self.detection_model(person_crop, conf=settings.DETECTION_CONF)
            if len(ppe_res[0].boxes) == 0:
                continue

            boxes = ppe_res[0].boxes.xyxy
            scores = ppe_res[0].boxes.conf
            classes = ppe_res[0].boxes.cls

            if settings.ENABLE_NMS and len(boxes) > 0:
                keep = apply_nms(boxes, scores, iou_threshold=settings.NMS_IOU_THRESHOLD)
                boxes, scores, classes = boxes[keep], scores[keep], classes[keep]

            # Stage 3 — Classification per PPE crop
            for i in range(len(boxes)):
                det_class_id = int(classes[i].cpu().numpy())
                if det_class_id not in self.detection_classes:
                    continue

                det_class_name = self.detection_classes[det_class_id]
                bbox_crop = boxes[i].cpu().numpy()
                det_conf = float(scores[i].cpu().numpy())

                ppe_crop = self._crop_bbox(person_crop, bbox_crop)
                if ppe_crop.size == 0:
                    continue

                cls_name, cls_conf = self._classify_crop(ppe_crop, det_class_name)
                if cls_conf < settings.CLASSIFICATION_CONF:
                    continue

                x1_o = int(p_bbox[0] + bbox_crop[0])
                y1_o = int(p_bbox[1] + bbox_crop[1])
                x2_o = int(p_bbox[0] + bbox_crop[2])
                y2_o = int(p_bbox[1] + bbox_crop[3])

                results_out.append(
                    {
                        "type": "ppe",
                        "bbox": [x1_o, y1_o, x2_o, y2_o],
                        "detection_class": det_class_name,
                        "detection_confidence": det_conf,
                        "classification_class": cls_name,
                        "classification_confidence": cls_conf,
                        "person_id": p_idx + 1,
                    }
                )

        return results_out

    #  Drawing
    @staticmethod
    def draw_results(frame: np.ndarray, results: list[dict]) -> np.ndarray:
        img = frame.copy()

        for r in results:
            x1, y1, x2, y2 = map(int, r["bbox"])

            if r["type"] == "forklift":
                color = (255, 0, 0)
                label = f"Forklift: {r['confidence']:.2f}"
            else:
                cls_name = r["classification_class"]
                color = (0, 0, 255) if "non-safety" in cls_name else (0, 255, 0)
                label = f"{cls_name}: {r['classification_confidence']:.2f}"

            cv2.rectangle(img, (x1, y1), (x2, y2), color, 2)
            (tw, th), bl = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 2)
            cv2.rectangle(img, (x1, y1 - th - bl - 5), (x1 + tw, y1), color, -1)
            cv2.putText(img, label, (x1, y1 - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 2)

        return img

#  Webcam manager (singleton-style, used by API)
class WebcamManager:
    def __init__(self, detector: TwoStageDetector):
        self.detector = detector
        self._cap: Optional[cv2.VideoCapture] = None
        self._lock = threading.Lock()
        self._running = False

        self._latest_frame: Optional[np.ndarray] = None
        self._latest_results: list[dict] = []
        self._thread: Optional[threading.Thread] = None

        self._ng_alerts: list[dict] = [] 
        self._save_dir_original = os.path.join(settings.SAVE_DIR, "Original")  
        self._save_dir_annotated = os.path.join(settings.SAVE_DIR, "Annotated")
        os.makedirs(self._save_dir_original, exist_ok=True)  
        os.makedirs(self._save_dir_annotated, exist_ok=True) 

    # control
    def start(self, camera_index: int = 0) -> None:
        with self._lock:
            if self._running:
                return
            self._cap = cv2.VideoCapture(camera_index)
            if not self._cap.isOpened():
                raise RuntimeError(f"Cannot open camera index {camera_index}")
            self._running = True

        self._thread = threading.Thread(target=self._capture_loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        with self._lock:
            self._running = False
        if self._thread:
            self._thread.join(timeout=3)
        if self._cap:
            self._cap.release()
            self._cap = None
        self._latest_frame = None
        self._latest_results = []

    @property
    def is_running(self) -> bool:
        return self._running

    # internal capture loop
    def _capture_loop(self) -> None:
        while self._running:
            if not self._cap or not self._cap.isOpened():
                break
            ret, frame = self._cap.read()
            if not ret:
                time.sleep(0.01)
                continue

            frame = cv2.flip(frame, 1)
            results = self.detector.predict_frame(frame)

            ng_items = [r for r in results if r.get("type") == "ppe" and "non-safety" in r.get("classification_class", "")]

            if ng_items:
                self._save_ng_images(frame, results, ng_items)

            with self._lock:
                self._latest_frame = frame.copy()
                self._latest_results = results

    def _save_ng_images(self, frame: np.ndarray, results: list[dict], ng_items: list[dict]) -> None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        filename = f"ng_{timestamp}.jpg"

        cv2.imwrite(os.path.join(self._save_dir_original, filename), frame)

        annotated = self.detector.draw_results(frame, results)
        cv2.imwrite(os.path.join(self._save_dir_annotated, filename), annotated)

        alert = {
            "timestamp": datetime.now().isoformat(),
            "filename": filename,
            "ng_detections": [
                {
                    "classification_class": r["classification_class"],
                    "classification_confidence": r["classification_confidence"],
                    "person_id": r.get("person_id"),
                    "bbox": r["bbox"],
                }
                for r in ng_items
            ],
        }

        with self._lock:
            self._ng_alerts.append(alert)
            if len(self._ng_alerts) > 100:
                self._ng_alerts.pop(0)

    def get_ng_alerts(self, limit: int = 20) -> list[dict]:
        with self._lock:
            return list(self._ng_alerts[-limit:])

    def clear_ng_alerts(self) -> None:
        with self._lock:
            self._ng_alerts.clear()

    #  public reads
    def get_latest_results(self) -> list[dict]:
        with self._lock:
            return list(self._latest_results)

    def get_annotated_jpeg(self) -> Optional[bytes]:
        """Return the latest annotated frame as JPEG bytes."""
        with self._lock:
            frame = self._latest_frame
            results = list(self._latest_results)

        if frame is None:
            return None

        annotated = self.detector.draw_results(frame, results)
        _, buf = cv2.imencode(".jpg", annotated)
        return buf.tobytes()