# 📘 PPE Safety Detection API — อธิบายโค้ดทีละฟังก์ชัน

> **วัตถุประสงค์**: เอกสารนี้อธิบายการทำงานของแต่ละฟังก์ชันใน API อย่างละเอียด เพื่อใช้เป็น Script สำหรับนำเสนอโค้ด

---

## ภาพรวมระบบ

ระบบ PPE Detection API ทำงานผ่านกล้องแบบ Real-time โดยใช้โมเดล YOLO แบบ **3 ขั้นตอน** (3-Stage Pipeline):

```mermaid
flowchart LR
    A[🎥 กล้องเว็บแคม] --> B[Stage 1\nตรวจจับ Person]
    B --> C[Stage 2\nตรวจจับ PPE]
    C --> D[Stage 3\nจำแนกประเภท PPE]
    D --> E[🔴 NG Alert\nถ้าไม่สวม Safety Glasses]
```

---

## 📁 config.py — การตั้งค่าระบบ

### `class Settings`

```python
class Settings(BaseSettings):
    PERSON_MODEL_PATH: str = "models/yolov8s-worldv2.pt"
    DETECTION_MODEL_PATH: str = "models/ppe.pt"
    CLASSIFICATION_MODEL_PATH: str = "models/classify.pt"
    ...
```

**อธิบาย**:
- เป็น class สำหรับเก็บ **ค่า Configuration** ทั้งหมดของระบบ
- ใช้ `pydantic_settings.BaseSettings` ซึ่งสามารถอ่านค่าจาก **Environment Variables** หรือไฟล์ `.env` ได้อัตโนมัติ
- แบ่งออกเป็น 4 กลุ่ม:

| กลุ่ม | ตัวแปร | ความหมาย |
|---|---|---|
| **Model Paths** | `PERSON_MODEL_PATH` | path โมเดลตรวจจับคน (YOLOWorld) |
| | `DETECTION_MODEL_PATH` | path โมเดลตรวจจับ PPE |
| | `CLASSIFICATION_MODEL_PATH` | path โมเดลจำแนกประเภท PPE |
| **Thresholds** | `PERSON_CONF` | ความมั่นใจขั้นต่ำในการตรวจจับคน (0–1) |
| | `DETECTION_CONF` | ความมั่นใจขั้นต่ำในการตรวจจับ PPE |
| | `CLASSIFICATION_CONF` | ความมั่นใจขั้นต่ำในการจำแนกประเภท |
| **Webcam** | `CAMERA_INDEX` | หมายเลขกล้อง (0 = กล้องแรก) |
| | `STREAM_FPS` | FPS สำหรับ Video Stream |
| **NMS** | `ENABLE_NMS` | เปิด/ปิด Non-Maximum Suppression |
| | `NMS_IOU_THRESHOLD` | ค่า IoU threshold สำหรับ NMS |
| **Storage** | `SAVE_DIR` | โฟลเดอร์บันทึกภาพที่ตรวจพบ NG |

> **ทำไมต้องใช้ pydantic?** เพราะ pydantic จะ validate type ให้อัตโนมัติ เช่น ถ้าตั้งค่า `PERSON_CONF=abc` ใน `.env` จะ error ทันที ปลอดภัยกว่าการใช้ `os.environ` ธรรมดา

---

## 📁 detection.py — หัวใจของระบบ

### [apply_nms(boxes, scores, iou_threshold)](file:///c:/Project/Video%20PPE/ppe-safety-detection/API/detection.py#16-19) — ฟังก์ชัน Helper

```python
def apply_nms(boxes, scores, iou_threshold: float = 0.25):
    keep = torch.ops.torchvision.nms(boxes, scores, iou_threshold)
    return keep
```

**อธิบาย**:
- **NMS (Non-Maximum Suppression)** คือเทคนิคกำจัด bounding box ที่ซ้ำซ้อนกัน
- รับ input คือรายการ boxes (พิกัด), scores (ความมั่นใจ), และค่า IoU threshold
- คืนค่า **index** ของ box ที่ควรเก็บไว้ (กรอกที่ดีที่สุด ไม่ซ้ำซ้อน)
- ใช้ `torch.ops.torchvision.nms` ซึ่งรันบน GPU ได้จึงเร็วมาก

> **ตัวอย่าง**: ถ้ากล้องเห็นแว่นตา 1 อัน แต่โมเดลสร้าง box มา 3 กรอบซ้อนกัน → NMS จะเลือกเก็บแค่กรอบที่ดีที่สุด 1 กรอบ

---

### `class TwoStageDetector` — ตัวจัดการโมเดล AI

#### [__init__(self)](file:///c:/Project/Video%20PPE/ppe-safety-detection/API/detection.py#177-192) — โหลดโมเดลทั้งหมด

```python
def __init__(self):
    self.person_model = YOLOWorld(settings.PERSON_MODEL_PATH)
    self.person_model.set_classes(["person"])
    self.detection_model = YOLO(settings.DETECTION_MODEL_PATH)
    self.classification_model = YOLO(settings.CLASSIFICATION_MODEL_PATH)
    self.detection_classes = {0: "glasses"}
    self.class_mapping = {"glasses": ["non-safety-glasses", "safety-glasses"]}
```

**อธิบาย**:
- ตรวจสอบก่อนว่าไฟล์โมเดลทั้ง 3 มีอยู่จริง ถ้าไม่มีจะ raise `FileNotFoundError` ทันที
- โหลดโมเดล 3 ตัว:
  - **`person_model`** (YOLOWorld): ตรวจจับ "คน" ในภาพ — ใช้ `set_classes(["person"])` เพื่อจำกัดให้หา person เท่านั้น
  - **`detection_model`** (YOLO): ตรวจจับ PPE ภายในภาพของแต่ละคน
  - **`classification_model`** (YOLO Classify): จำแนกว่า PPE ที่เจอเป็น safety หรือ non-safety
- `detection_classes`: map class ID → ชื่อ (ปัจจุบัน ID 0 = "glasses")
- `class_mapping`: บอกว่า "glasses" มีประเภทย่อย 2 แบบ คือ safety กับ non-safety

---

#### [_crop_bbox(self, image, bbox)](file:///c:/Project/Video%20PPE/ppe-safety-detection/API/detection.py#49-52) — ตัดภาพตาม bounding box

```python
def _crop_bbox(self, image: np.ndarray, bbox) -> np.ndarray:
    x1, y1, x2, y2 = map(int, bbox)
    return image[y1:y2, x1:x2]
```

**อธิบาย**:
- รับภาพ (numpy array) และพิกัดกรอบ [(x1, y1, x2, y2)](file:///c:/Project/Video%20PPE/ppe-safety-detection/API/detection.py#206-216)
- **crop** ภาพออกมาเฉพาะส่วนที่อยู่ในกรอบนั้น ด้วย numpy array slicing
- ใช้ `map(int, bbox)` เพื่อแปลง float → int ก่อน เพราะ numpy ต้องการ integer index

> ฟังก์ชันนี้ถูกเรียก 2 ครั้งใน pipeline: ครั้งแรก crop คน, ครั้งที่สอง crop PPE จากภาพคน

---

#### [_classify_crop(self, crop, detected_class)](file:///c:/Project/Video%20PPE/ppe-safety-detection/API/detection.py#53-72) — จำแนกประเภท PPE

```python
def _classify_crop(self, crop: np.ndarray, detected_class: str):
    results = self.classification_model(crop, verbose=False)
    probs = results[0].probs
    top1_idx = probs.top1
    top1_conf = probs.top1conf.item()
    predicted_class = results[0].names[top1_idx]
    ...
    return predicted_class, top1_conf
```

**อธิบาย**:
- รับภาพที่ crop มาแล้ว (ส่วน PPE) และชื่อ class ที่ detect ได้ (เช่น "glasses")
- ส่งภาพเข้า classification model เพื่อดูว่าเป็น `safety-glasses` หรือ `non-safety-glasses`
- **Logic พิเศษ**: ถ้าโมเดลทายได้ class ที่ไม่อยู่ใน `class_mapping` (เช่น ทายเป็น class อื่นที่ไม่เกี่ยวข้อง) → จะ **วนหา class ที่เกี่ยวข้องที่มี confidence สูงสุด** แทน
- คืนค่า [(ชื่อ class, ความมั่นใจ)](file:///c:/Project/Video%20PPE/ppe-safety-detection/API/detection.py#206-216)

> **ทำไมต้องทำแบบนี้?** เพราะ YOLO Classify จะให้คะแนนกับทุก class เสมอ ถ้า top1 ไม่ตรง เราต้องหา class ที่ relevance ที่ดีที่สุดเอง

---

#### [predict_frame(self, frame)](file:///c:/Project/Video%20PPE/ppe-safety-detection/API/detection.py#74-151) — ประมวลผลภาพ 1 ภาพ (3-Stage Pipeline)

```python
def predict_frame(self, frame: np.ndarray) -> list[dict]:
```

**อธิบาย — ทำงาน 3 ขั้นตอน**:

**ขั้นที่ 1 — Person Detection**:
- ส่งภาพเต็มเข้า `person_model`
- วนลูปทุก bounding box ที่ได้
- ถ้า detect ได้ "forklift" → บันทึกผลและข้ามไปคนถัดไปทันที (ไม่ต้อง detect PPE ใน forklift)
- ถ้าเป็น "person" → crop ภาพเฉพาะส่วนคนนั้น

**ขั้นที่ 2 — PPE Detection ภายใน crop คน**:
- ส่งภาพ crop เข้า `detection_model` เพื่อหา PPE
- ถ้าไม่เจอ PPE เลย → ข้ามไป
- ถ้าเปิด NMS ไว้ → กรอง box ซ้ำซ้อนออก

**ขั้นที่ 3 — Classification ต่อ PPE แต่ละอัน**:
- crop ส่วน PPE ออกมาจากภาพ crop คน
- ส่งเข้า [_classify_crop()](file:///c:/Project/Video%20PPE/ppe-safety-detection/API/detection.py#53-72) เพื่อจำแนกว่า safety หรือ non-safety
- ถ้า confidence ต่ำกว่า threshold → ทิ้งผลนั้น
- **คำนวณพิกัดกลับไปบนภาพต้นฉบับ** (เพราะ crop 2 ชั้น จึงต้องบวก offset ของตำแหน่งคน)
- บันทึกผลเป็น dict และ append เข้า `results_out`

**ผลลัพธ์ที่คืน**: list ของ dict แต่ละตัวมีโครงสร้าง:
```json
{
  "type": "ppe",
  "bbox": [x1, y1, x2, y2],
  "detection_class": "glasses",
  "detection_confidence": 0.87,
  "classification_class": "non-safety-glasses",
  "classification_confidence": 0.92,
  "person_id": 1
}
```

---

#### [draw_results(frame, results)](file:///c:/Project/Video%20PPE/ppe-safety-detection/API/detection.py#153-174) — วาดกรอบบนภาพ (Static Method)

```python
@staticmethod
def draw_results(frame: np.ndarray, results: list[dict]) -> np.ndarray:
```

**อธิบาย**:
- รับภาพและผลจาก [predict_frame()](file:///c:/Project/Video%20PPE/ppe-safety-detection/API/detection.py#74-151)
- วนลูปทุก detection และวาดกรอบด้วย OpenCV:
  - 🔵 **สีฟ้า** → Forklift
  - 🔴 **สีแดง** → `non-safety-glasses` (ไม่สวมแว่น Safety)
  - 🟢 **สีเขียว** → `safety-glasses` (สวมแว่น Safety)
- วาด label บนพื้นหลังสีเดียวกับกรอบ เพื่อให้อ่านได้ชัด
- คืนค่าเป็นภาพใหม่ (ไม่แก้ภาพต้นฉบับ เพราะใช้ `frame.copy()`)

> เป็น `@staticmethod` เพราะไม่ต้องเข้าถึง `self` ใดๆ — รับแค่ภาพกับผลเข้าไปก็ทำงานได้

---

### `class WebcamManager` — จัดการ Webcam แบบ Real-time

#### [__init__(self, detector)](file:///c:/Project/Video%20PPE/ppe-safety-detection/API/detection.py#177-192) — ตั้งค่าเริ่มต้น

```python
def __init__(self, detector: TwoStageDetector):
```

**อธิบาย**:
- รับ [TwoStageDetector](file:///c:/Project/Video%20PPE/ppe-safety-detection/API/detection.py#20-174) มาใช้งาน
- สร้าง `threading.Lock()` สำหรับป้องกันการแก้ไขข้อมูลพร้อมกัน (Thread Safety)
- สร้างโฟลเดอร์บันทึกภาพ NG:
  - `non-safety_Image/Original/` — ภาพต้นฉบับ
  - `non-safety_Image/Annotated/` — ภาพที่วาดกรอบแล้ว
- ตัวแปรสำคัญ: `_latest_frame`, [_latest_results](file:///c:/Project/Video%20PPE/ppe-safety-detection/API/detection.py#280-283), [_ng_alerts](file:///c:/Project/Video%20PPE/ppe-safety-detection/API/main.py#95-102)

---

#### [start(self, camera_index)](file:///c:/Project/Video%20PPE/ppe-safety-detection/API/detection.py#194-205) — เริ่มกล้อง

```python
def start(self, camera_index: int = 0) -> None:
```

**อธิบาย**:
- ใช้ `threading.Lock` เพื่อป้องกัน race condition
- เปิดกล้องด้วย `cv2.VideoCapture(camera_index)`
- ถ้าเปิดกล้องไม่ได้ → raise `RuntimeError`
- สร้าง **background thread** (`daemon=True`) เพื่อรัน [_capture_loop](file:///c:/Project/Video%20PPE/ppe-safety-detection/API/detection.py#222-242) แยกออกไป ไม่บล็อก API

---

#### [stop(self)](file:///c:/Project/Video%20PPE/ppe-safety-detection/API/detection.py#206-216) — หยุดกล้อง

```python
def stop(self) -> None:
```

**อธิบาย**:
- ตั้ง `_running = False` เพื่อสั่งให้ loop หยุด
- รอให้ thread จบงาน (ไม่เกิน 3 วินาที) ด้วย `thread.join(timeout=3)`
- Release กล้อง และล้างข้อมูล frame/results

---

#### [is_running](file:///c:/Project/Video%20PPE/ppe-safety-detection/API/detection.py#217-220) — Property ตรวจสถานะ

```python
@property
def is_running(self) -> bool:
    return self._running
```

**อธิบาย**:
- ใช้ `@property` เพื่อให้เรียกใช้เหมือน attribute: `webcam.is_running`
- ส่งคืนสถานะว่ากล้องกำลังทำงานอยู่หรือไม่

---

#### [_capture_loop(self)](file:///c:/Project/Video%20PPE/ppe-safety-detection/API/detection.py#222-242) — Loop หลักของการจับภาพ (Internal)

```python
def _capture_loop(self) -> None:
```

**อธิบาย** — นี่คือ loop ที่รันตลอดเวลา:
1. อ่านภาพจากกล้องด้วย `_cap.read()`
2. **Flip ภาพในแนวนอน** (`cv2.flip(frame, 1)`) เพื่อทำเป็น mirror เหมือนกระจก
3. ส่งภาพเข้า `detector.predict_frame()` เพื่อวิเคราะห์
4. กรองหา **NG items** (ที่มี `non-safety` ในชื่อ class)
5. ถ้ามี NG → เรียก [_save_ng_images()](file:///c:/Project/Video%20PPE/ppe-safety-detection/API/detection.py#243-270) เพื่อบันทึกภาพ
6. อัพเดต `_latest_frame` และ [_latest_results](file:///c:/Project/Video%20PPE/ppe-safety-detection/API/detection.py#280-283) ด้วย Lock เพื่อ Thread Safety

---

#### [_save_ng_images(self, frame, results, ng_items)](file:///c:/Project/Video%20PPE/ppe-safety-detection/API/detection.py#243-270) — บันทึกภาพที่ตรวจพบ NG

```python
def _save_ng_images(self, frame, results, ng_items) -> None:
```

**อธิบาย**:
- สร้างชื่อไฟล์จาก timestamp: `ng_20250324_123456_789012.jpg`
- บันทึกภาพ 2 ไฟล์:
  - **Original**: ภาพดิบจากกล้อง
  - **Annotated**: ภาพที่วาดกรอบแล้ว
- สร้าง alert dict บันทึกข้อมูลการตรวจพบ และ append เข้า [_ng_alerts](file:///c:/Project/Video%20PPE/ppe-safety-detection/API/main.py#95-102)
- จำกัด max 100 alerts (ถ้าเกิน จะลบ alert เก่าสุดออก)

---

#### [get_ng_alerts(self, limit)](file:///c:/Project/Video%20PPE/ppe-safety-detection/API/main.py#95-102) — ดึง NG Alerts

```python
def get_ng_alerts(self, limit: int = 20) -> list[dict]:
```

**อธิบาย**:
- ใช้ Lock ก่อน แล้วคืน list ของ alerts ล่าสุด (จำนวนตาม `limit`)
- ใช้ `[-limit:]` เพื่อดึงรายการท้ายสุดออกมา

---

#### [clear_ng_alerts(self)](file:///c:/Project/Video%20PPE/ppe-safety-detection/API/main.py#103-107) — ล้าง NG Alerts

```python
def clear_ng_alerts(self) -> None:
```

**อธิบาย**: ล้าง list [_ng_alerts](file:///c:/Project/Video%20PPE/ppe-safety-detection/API/main.py#95-102) ทั้งหมด พร้อม Lock เพื่อความปลอดภัย

---

#### [get_latest_results(self)](file:///c:/Project/Video%20PPE/ppe-safety-detection/API/detection.py#280-283) — ดึงผล Detection ล่าสุด

```python
def get_latest_results(self) -> list[dict]:
```

**อธิบาย**: คืน copy ของ [_latest_results](file:///c:/Project/Video%20PPE/ppe-safety-detection/API/detection.py#280-283) (ผลจากภาพล่าสุดที่วิเคราะห์แล้ว) อย่างปลอดภัยด้วย Lock

---

#### [get_annotated_jpeg(self)](file:///c:/Project/Video%20PPE/ppe-safety-detection/API/detection.py#284-296) — ดึงภาพล่าสุดเป็น JPEG bytes

```python
def get_annotated_jpeg(self) -> Optional[bytes]:
```

**อธิบาย**:
- ดึง frame และ results ล่าสุดด้วย Lock (ปลดล็อกก่อนทำงานหนัก เพื่อไม่บล็อก thread อื่น)
- ถ้ายังไม่มีภาพ → คืน `None`
- วาดกรอบด้วย [draw_results()](file:///c:/Project/Video%20PPE/ppe-safety-detection/API/detection.py#153-174)
- Encode เป็น JPEG ด้วย `cv2.imencode()` และคืน bytes

> ฟังก์ชันนี้ถูกเรียกทุกๆ `1/30 วินาที` โดย API `/detection/stream` เพื่อสร้าง video stream

---

## 📁 main.py — FastAPI Routes

### [lifespan(app)](file:///c:/Project/Video%20PPE/ppe-safety-detection/API/main.py#15-25) — App Lifecycle Management

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    detector = TwoStageDetector()
    webcam = WebcamManager(detector)
    yield
    webcam.stop()
```

**อธิบาย**:
- ใช้ `@asynccontextmanager` สำหรับจัดการ lifecycle ของ FastAPI app
- **ก่อน `yield`**: รันตอน **Startup** — โหลดโมเดลและเริ่ม detector/webcam objects
- **หลัง `yield`**: รันตอน **Shutdown** — หยุด webcam อย่างสะอาด
- ข้อดี: โหลดโมเดลแค่ **ครั้งเดียว** ตอนเปิด server ไม่ต้องโหลดซ้ำทุก request

---

### `GET /sw.js` — Service Worker Stub

```python
@app.get("/sw.js", include_in_schema=False)
def service_worker():
    return Response(status_code=204)
```

**อธิบาย**: คืน 204 No Content เพื่อป้องกัน browser ฟ้อง error เมื่อเรียก `/sw.js` (Service Worker)

---

### `POST /detection/start` — เริ่มการตรวจจับ

```python
@app.post("/detection/start")
def start_detection(camera_index: int = settings.CAMERA_INDEX):
```

**อธิบาย**:
- รับ `camera_index` เป็น query parameter (default จาก config)
- ถ้ากล้องทำงานอยู่แล้ว → `400 Bad Request`
- เรียก `webcam.start()` — ถ้ากล้องเปิดไม่ได้ → `500 Internal Server Error`
- คืน `{"status": "started", "camera_index": 0}`

---

### `POST /detection/stop` — หยุดการตรวจจับ

```python
@app.post("/detection/stop")
def stop_detection():
```

**อธิบาย**:
- ถ้ากล้องไม่ได้ทำงาน → `400 Bad Request`
- เรียก `webcam.stop()` และคืน `{"status": "stopped"}`

---

### `GET /detection/status` — ดูสถานะปัจจุบัน

```python
@app.get("/detection/status")
def detection_status():
```

**อธิบาย**:
- คืนสถานะว่า running หรือไม่ พร้อมผล detection ล่าสุด
- ถ้ากล้องไม่ได้ทำงาน → [results](file:///c:/Project/Video%20PPE/ppe-safety-detection/API/detection.py#153-174) จะเป็น list ว่าง

---

### `GET /detection/stream` — MJPEG Video Stream

```python
@app.get("/detection/stream")
async def detection_stream():
```

**อธิบาย**:
- ถ้ากล้องไม่ได้ทำงาน → `400 Bad Request`
- สร้าง **async generator** [frame_generator()](file:///c:/Project/Video%20PPE/ppe-safety-detection/API/main.py#78-85):
  - วนลูปตลอด ดึงภาพ JPEG จาก `webcam.get_annotated_jpeg()`
  - ส่งออกเป็น **MJPEG format** (multipart boundary)
  - รอ `1/30 วินาที` ต่อเฟรม (30 FPS)
- คืน `StreamingResponse` ที่ frontend สามารถแสดงผลใน `<img src="...">` ได้ทันที

> **MJPEG** คือการส่ง JPEG ต่อๆ กันอย่างต่อเนื่อง เหมือนดูวิดีโอ ไม่ต้องใช้ WebSocket

---

### `GET /health` — Health Check

```python
@app.get("/health")
def health():
    return {"status": "ok", "model_loaded": detector is not None}
```

**อธิบาย**: ใช้ตรวจว่า server ทำงาน และโหลดโมเดลได้หรือยัง — เหมาะสำหรับ monitoring หรือ CI/CD

---

### `GET /detection/alerts` — ดู NG Alerts

```python
@app.get("/detection/alerts")
def get_ng_alerts(limit: int = 20):
```

**อธิบาย**:
- รับ `limit` เป็น query parameter (max = 100)
- คืน alerts ล่าสุดที่ตรวจพบ non-safety glasses พร้อมข้อมูล timestamp, filename, bbox

---

### `DELETE /detection/alerts` — ล้าง NG Alerts

```python
@app.delete("/detection/alerts")
def clear_ng_alerts():
```

**อธิบาย**: ล้าง alert ทั้งหมดในหน่วยความจำ คืน `{"status": "cleared"}`

---

## สรุปภาพรวม API Endpoints

| Method | Endpoint | หน้าที่ |
|--------|----------|---------|
| `POST` | `/detection/start` | เริ่มเปิดกล้องและตรวจจับ |
| `POST` | `/detection/stop` | หยุดกล้อง |
| `GET` | `/detection/status` | ดูสถานะและผลล่าสุด |
| `GET` | `/detection/stream` | MJPEG Video Stream |
| `GET` | `/detection/alerts` | ดู NG Alerts |
| `DELETE` | `/detection/alerts` | ล้าง Alerts |
| `GET` | `/health` | Health Check |

---

## Flow การทำงานทั้งระบบ

```mermaid
sequenceDiagram
    participant C as Frontend (Next.js)
    participant A as FastAPI
    participant W as WebcamManager
    participant D as TwoStageDetector

    C->>A: POST /detection/start
    A->>W: webcam.start()
    W->>W: _capture_loop() (background thread)
    loop ทุกเฟรม
        W->>D: predict_frame(frame)
        D-->>W: results[]
        W->>W: บันทึกภาพถ้าเจอ NG
    end
    C->>A: GET /detection/stream
    A->>W: get_annotated_jpeg()
    W-->>A: JPEG bytes
    A-->>C: MJPEG stream
    C->>A: GET /detection/alerts
    A->>W: get_ng_alerts()
    W-->>A: alerts[]
    A-->>C: JSON alerts
```
