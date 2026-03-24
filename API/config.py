from pydantic_settings import BaseSettings
from pathlib import Path

class Settings(BaseSettings):
    # Model paths
    PERSON_MODEL_PATH: str = "models/yolov8s-worldv2.pt"
    DETECTION_MODEL_PATH: str = "models/ppe.pt"
    CLASSIFICATION_MODEL_PATH: str = "models/classify.pt"

    # Inference thresholds
    PERSON_CONF: float = 0.5
    DETECTION_CONF: float = 0.5
    CLASSIFICATION_CONF: float = 0.5
    NMS_IOU_THRESHOLD: float = 0.5

    # Webcam
    CAMERA_INDEX: int = 0
    STREAM_FPS: int = 30

    # NMS
    ENABLE_NMS: bool = True

    SAVE_DIR: str = str("non-safety_Image")

    class Config:
        env_file = ".env"

settings = Settings()