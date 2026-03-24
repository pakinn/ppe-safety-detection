import cv2
import numpy as np
from ultralytics import YOLO, YOLOWorld
import torch
from torchvision import transforms
from PIL import Image
import os
import ssl
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

def apply_nms(boxes, scores, iou_threshold=0.25):
    keep = torch.ops.torchvision.nms(boxes, scores, iou_threshold)
    return keep

class TwoStageDetector:
    def __init__(self, detection_model_path, classification_model_path, person_model_path, enable_nms=True):
        import os

        self.enable_nms = enable_nms
        
        os.environ['REQUESTS_CA_BUNDLE'] = ''
        os.environ['CURL_CA_BUNDLE'] = ''
        
        # Check if model files exist
        if not os.path.exists(person_model_path):
            raise FileNotFoundError(f"Person model not found: {person_model_path}")
        if not os.path.exists(detection_model_path):
            raise FileNotFoundError(f"Detection model not found: {detection_model_path}")
        if not os.path.exists(classification_model_path):
            raise FileNotFoundError(f"Classification model not found: {classification_model_path}")
        
        person_model_path = os.path.abspath(person_model_path)
        detection_model_path = os.path.abspath(detection_model_path)
        classification_model_path = os.path.abspath(classification_model_path)
        
        print(f"Loading person detection model from: {person_model_path}")
        print(f"Loading PPE detection model from: {detection_model_path}")
        print(f"Loading classification model from: {classification_model_path}")
        
        self.person_model = YOLOWorld(person_model_path)
        self.person_model.set_classes(["person"])
        
        self.detection_model = YOLO(detection_model_path)
        
        self.classification_model = YOLO(classification_model_path)
        
        # Detection classes
        self.detection_classes = {
            0: 'glasses',
        }
        
        self.class_mapping = {
            'glasses': ['non-safety-glasses', 'safety-glasses'],
        }
    
    def detect_objects(self, image, conf_threshold=0.5):
        results = self.detection_model(image, conf=conf_threshold)
        return results[0]
    
    def crop_bbox(self, image, bbox):
        x1, y1, x2, y2 = map(int, bbox)
        cropped = image[y1:y2, x1:x2]
        return cropped
    
    def classify_crop(self, crop_image, detected_class):
        # Run YOLO classification
        results = self.classification_model(crop_image, verbose=False)
        
        # Get top prediction
        probs = results[0].probs
        top1_idx = probs.top1
        top1_conf = probs.top1conf.item()
        
        # Get class name from model's names dict
        predicted_class = results[0].names[top1_idx]
        
        # Get relevant classes for this detection
        relevant_classes = self.class_mapping.get(detected_class, [])
        
        # Filter by relevant classes (optional)
        if relevant_classes and predicted_class not in relevant_classes:
            # Find best prediction from relevant classes
            best_conf = 0
            best_class = predicted_class
            
            for idx, conf in enumerate(probs.data):
                class_name = results[0].names[idx]
                if class_name in relevant_classes and conf > best_conf:
                    best_conf = conf.item()
                    best_class = class_name
            
            if best_conf > 0:
                predicted_class = best_class
                top1_conf = best_conf
        
        return predicted_class, top1_conf
    
    def process_image(self, image_path, person_conf=0.5, detection_conf=0.5, classification_conf=0.5, nms_iou_threshold=0.25):
        # Read image
        image = cv2.imread(image_path)
        
        # Stage 1: Person Detection
        person_results = self.person_model(image, conf=person_conf)
        person_boxes = person_results[0].boxes
        
        print(f"Found {len(person_boxes)} person(s)/forklift(s)")
        
        final_results = []
        
        # Process each person/forklift
        for person_idx, person_box in enumerate(person_boxes):
            person_bbox = person_box.xyxy[0].cpu().numpy()
            person_conf_score = person_box.conf[0].cpu().numpy()
            person_class_id = int(person_box.cls[0].cpu().numpy())
            
            # Get class name from model
            person_class_name = self.person_model.names[person_class_id]
            
            if person_class_name.lower() == 'forklift':
                result = {
                    'bbox': [int(person_bbox[0]), int(person_bbox[1]), 
                            int(person_bbox[2]), int(person_bbox[3])],
                    'type': 'forklift',
                    'confidence': float(person_conf_score),
                    'person_id': None
                }
                final_results.append(result)
                print(f"Found forklift (conf: {person_conf_score:.2f})")
                continue
            
            print(f"\nProcessing person {person_idx + 1} (conf: {person_conf_score:.2f})")
            
            # Crop person region
            person_crop = self.crop_bbox(image, person_bbox)
            
            if person_crop.size == 0:
                continue
            
            # Stage 2: PPE Detection within person region
            ppe_results = self.detection_model(person_crop, conf=detection_conf)
            
            if len(ppe_results[0].boxes) > 0:
                boxes = ppe_results[0].boxes.xyxy
                scores = ppe_results[0].boxes.conf
                classes = ppe_results[0].boxes.cls
                
                # Apply NMS
                if self.enable_nms and len(boxes) > 0:
                    keep = apply_nms(boxes, scores, iou_threshold=nms_iou_threshold)
                    boxes = boxes[keep]
                    scores = scores[keep]
                    classes = classes[keep]
                    print(f"  NMS: {len(ppe_results[0].boxes)} → {len(boxes)} PPE items")
                else:
                    print(f"  Found {len(boxes)} PPE items")
                
                # Stage 3: Classification for each PPE detection
                for i in range(len(boxes)):
                    bbox_in_crop = boxes[i].cpu().numpy()
                    det_conf = scores[i].cpu().numpy()
                    det_class_id = int(classes[i].cpu().numpy())
                    if det_class_id not in self.detection_classes:
                        print(f"  Warning: Unknown class ID {det_class_id}, skipping...")
                        continue

                    det_class_name = self.detection_classes[det_class_id]
                    
                    # Crop PPE from person crop
                    ppe_crop = self.crop_bbox(person_crop, bbox_in_crop)
                    
                    if ppe_crop.size > 0:
                        class_name, class_conf = self.classify_crop(ppe_crop, det_class_name)
                        
                        if class_conf >= classification_conf:
                            # Convert bbox coordinates back to original image space
                            x1_orig = int(person_bbox[0] + bbox_in_crop[0])
                            y1_orig = int(person_bbox[1] + bbox_in_crop[1])
                            x2_orig = int(person_bbox[0] + bbox_in_crop[2])
                            y2_orig = int(person_bbox[1] + bbox_in_crop[3])
                            
                            result = {
                                'bbox': [x1_orig, y1_orig, x2_orig, y2_orig],
                                'detection_class': det_class_name,
                                'detection_confidence': float(det_conf),
                                'classification_class': class_name,
                                'classification_confidence': float(class_conf),
                                'person_id': person_idx + 1,
                                'type': 'ppe'
                            }
                            final_results.append(result)
        
        return final_results, image
    
    def draw_results(self, image, results):
        img_draw = image.copy()
        
        for result in results:
            x1, y1, x2, y2 = map(int, result['bbox'])
            
            if result.get('type') == 'forklift':
                color = (255, 0, 0) 
                label = f"Forklift: {result['confidence']:.2f}"
                
                # Draw bbox
                cv2.rectangle(img_draw, (x1, y1), (x2, y2), color, 2)
                
                # Get text size for background
                (text_width, text_height), baseline = cv2.getTextSize(
                    label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 2
                )
                
                # Draw background rectangle for text
                cv2.rectangle(img_draw, 
                             (x1, y1 - text_height - baseline - 5),
                             (x1 + text_width, y1),
                             color, -1)
                
                # Draw text in white
                cv2.putText(img_draw, label, (x1, y1 - 5), 
                           cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 2)
                continue
            
            class_name = result['classification_class']
            conf = result['classification_confidence']
            
            display_name = class_name
            
            if 'non-safety' in display_name:
                color = (0, 0, 255)  # Red (BGR format)
            else:
                color = (0, 255, 0)  # Green (BGR format)
            
            # Draw bbox
            cv2.rectangle(img_draw, (x1, y1), (x2, y2), color, 2)
            
            # Draw label with background
            label = f"{display_name}: {conf:.2f}"
            
            # Get text size for background
            (text_width, text_height), baseline = cv2.getTextSize(
                label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 2
            )
            
            # Draw background rectangle for text
            cv2.rectangle(img_draw, 
                         (x1, y1 - text_height - baseline - 5),
                         (x1 + text_width, y1),
                         color, -1)
            
            # Draw text in white
            cv2.putText(img_draw, label, (x1, y1 - 5), 
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 2)
        
        return img_draw
    
    def process_video(self, video_path, output_path=None, person_conf=0.5, detection_conf=0.5, 
                     classification_conf=0.5, nms_iou_threshold=0.25):
        """Process video file"""
        cap = cv2.VideoCapture(video_path)
        
        if not cap.isOpened():
            raise ValueError(f"Cannot open video: {video_path}")
        
        # Get video properties
        fps = int(cap.get(cv2.CAP_PROP_FPS))
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        
        print(f"Video: {width}x{height} @ {fps}fps, {total_frames} frames")
        
        # Setup output video
        if output_path is None:
            output_path = f"result_{os.path.basename(video_path)}"
        
        fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        out = cv2.VideoWriter(output_path, fourcc, fps, (width, height))
        
        frame_count = 0
        
        try:
            while True:
                ret, frame = cap.read()
                if not ret:
                    break
                
                frame_count += 1
                print(f"\rProcessing frame {frame_count}/{total_frames}", end='', flush=True)
                
                # Save frame temporarily
                temp_path = 'temp_frame.jpg'
                cv2.imwrite(temp_path, frame)
                
                # Process frame
                results, _ = self.process_image(
                    temp_path,
                    person_conf=person_conf,
                    detection_conf=detection_conf,
                    classification_conf=classification_conf,
                    nms_iou_threshold=nms_iou_threshold
                )
                
                # Draw results
                result_frame = self.draw_results(frame, results)
                out.write(result_frame)
        
        finally:
            cap.release()
            out.release()
            if os.path.exists('temp_frame.jpg'):
                os.remove('temp_frame.jpg')
            print(f"\n\nVideo saved to {output_path}")

    def process_webcam(self, camera_index=0, person_conf=0.5, detection_conf=0.5,
                    classification_conf=0.5, nms_iou_threshold=0.25):
        cap = cv2.VideoCapture(camera_index)

        if not cap.isOpened():
            raise ValueError(f"Cannot open camera index: {camera_index}")

        print("Webcam started. Press 'q' to quit.")

        try:
            while True:
                ret, frame = cap.read()
                if not ret:
                    print("Failed to grab frame")
                    break

                frame = cv2.flip(frame, 1)

                # Save frame temporarily
                temp_path = 'temp_webcam_frame.jpg'
                cv2.imwrite(temp_path, frame)

                # Process frame
                results, _ = self.process_image(
                    temp_path,
                    person_conf=person_conf,
                    detection_conf=detection_conf,
                    classification_conf=classification_conf,
                    nms_iou_threshold=nms_iou_threshold
                )

                # Draw results
                result_frame = self.draw_results(frame, results)

                cv2.imshow('PPE Detection - Webcam', result_frame)

                if cv2.waitKey(1) & 0xFF == ord('q'):
                    break
        finally:
            cap.release()
            cv2.destroyAllWindows()
            if os.path.exists('temp_webcam_frame.jpg'):
                os.remove('temp_webcam_frame.jpg')
            print("Webcam stopped.")

if __name__ == "__main__":
    import sys
    
    if len(sys.argv) < 2:
        print("Usage: python predict.py <image_or_video_path>")
        print("       python predict.py --webcam [camera_index]")
        sys.exit(1)

    # Initialize detector
    detector = TwoStageDetector(
        person_model_path=r"yolov8s-worldv2.pt",
        detection_model_path=r"ppe.pt",
        classification_model_path=r"classify.pt",
        enable_nms=True
    )

    if sys.argv[1] == '--webcam':
        camera_index = int(sys.argv[2]) if len(sys.argv) > 2 else 0
        print(f"Starting webcam (index: {camera_index})...")
        detector.process_webcam(
            camera_index=camera_index,
            person_conf=0.5,
            detection_conf=0.5,
            classification_conf=0.5,
            nms_iou_threshold=0.5
        )
        sys.exit(0)

    input_path = sys.argv[1]
    if not os.path.exists(input_path):
        print(f"Error: File not found: {input_path}")
        sys.exit(1)

    video_extensions = ['.mp4', '.avi', '.mov', '.mkv', '.flv', '.wmv']
    file_ext = os.path.splitext(input_path)[1].lower()
    
    if file_ext in video_extensions:
        print("Processing video...")
        detector.process_video(
            video_path=input_path,
            person_conf=0.5,
            detection_conf=0.5,
            classification_conf=0.5,
            nms_iou_threshold=0.5
        )
    else:
        print("Processing image...")
        results, original_image = detector.process_image(
            image_path=input_path,
            person_conf=0.5,
            detection_conf=0.5,
            classification_conf=0.5,
            nms_iou_threshold=0.5
        )
        
        for i, result in enumerate(results):
            print(f"\nDetection {i+1}:")
            if result.get('type') == 'forklift':
                print(f"  Type: Forklift")
                print(f"  Confidence: {result['confidence']:.2f}")
            else:
                print(f"  Detection: {result['detection_class']} ({result['detection_confidence']:.2f})")
                print(f"  Classification: {result['classification_class']} ({result['classification_confidence']:.2f})")
            print(f"  BBox: {result['bbox']}")
        
        output_name = f"result_{os.path.basename(input_path)}"
        result_image = detector.draw_results(original_image, results)
        cv2.imwrite(output_name, result_image)
        print(f"\nResult saved to {output_name}")