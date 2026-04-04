import cv2
from ultralytics import YOLOWorld

model = YOLOWorld(r'API\models\yolov8s-worldv2.pt')
model.set_classes(["person"])
model.track(source=0, show=True)