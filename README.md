# UI Documentation & Presentation Script
# PPE Safety Monitor — Real-time Detection Dashboard

> **สำหรับ**: Script นำเสนอโค้ด  
> **Stack**: Next.js 14 · TypeScript · Tailwind CSS  
> **ไฟล์หลัก**: `src/app/Home.tsx`

---

## ภาพรวมของระบบ (System Overview)

> 💬 *"ระบบนี้แบ่งออกเป็น 2 ส่วนหลัก คือ UI ที่สร้างด้วย Next.js และ Backend API ที่สร้างด้วย FastAPI และ Python ทั้งสองส่วนทำงานแยกกัน โดย UI จะคุยกับ Backend ผ่าน HTTP เท่านั้น"*

```
┌─────────────────────────┐        HTTP / MJPEG       ┌──────────────────────────┐
│   Next.js UI (port 3000)│ ◄────────────────────────► │  FastAPI API (port 8080) │
│   src/app/Home.tsx      │                            │  API/main.py             │
└─────────────────────────┘                            └──────────────────────────┘
```

---

## ส่วนที่ 1 — โครงสร้าง Component (Component Tree)

> 💬 *"มาเริ่มที่โครงสร้างของ UI ครับ โปรเจคนี้ใช้ Next.js App Router ไฟล์ `page.tsx` ทำหน้าที่เป็นหน้าหลัก ซึ่งภายในก็แค่ import และ render Component ชื่อ `Home` มาจากไฟล์ `Home.tsx` ทั้งหมดของ Logic และ UI จะอยู่ในไฟล์นี้ไฟล์เดียว"*

```
src/app/
├── layout.tsx        ← Root Layout: กำหนด font และ metadata ของทั้งแอป
├── page.tsx          ← Next.js Page: แค่ import แล้ว render <Home />
├── Home.tsx          ← Main Component: Logic และ UI ทั้งหมดอยู่ที่นี่
└── globals.css       ← CSS Variables: สีหลัก, font, animation
```

> 💬 *"ภายใน `Home.tsx` แบ่ง UI ออกเป็น 3 ส่วนหลัก ได้แก่ Header ด้านบน, Left Panel สำหรับแสดง Video Stream, และ Right Panel สำหรับแสดงสถานะการตรวจจับ"*

```
<Home>
├── <header>
│   ├── Logo + ชื่อระบบ
│   ├── Health Indicator (ไฟสีเขียว/แดง + ข้อความสถานะ)
│   └── <Clock> — แสดงเวลาจริง (update ทุก 1 วินาที)
│
└── <main>  [grid 2 คอลัมน์]
    │
    ├── Left Panel (คอลัมน์กว้าง)
    │   ├── Video Stream Area
    │   │   ├── <img src="/detection/stream"> ← MJPEG stream (ขณะ running)
    │   │   ├── "No Signal" placeholder (ขณะหยุด)
    │   │   ├── Badge "LIVE" (ซ้ายบน, ขณะ running)
    │   │   └── Chip "OK ×N / NG ×N" (ซ้ายล่าง, ขณะมี detection)
    │   └── Controls Bar
    │       ├── ปุ่ม ▶ Start (สีเขียว)
    │       ├── ปุ่ม ■ Stop  (สีแดง)
    │       └── ข้อความ "N detection(s) active"
    │
    └── Right Panel (คอลัมน์แคบ 340px)
        ├── Status Box ← OK (เขียว) หรือ NG (แดง)
        ├── Active Detections List ← รายการบุคคลที่ตรวจจับได้
        ├── Divider
        └── NG Alert Log ← ประวัติการแจ้งเตือน + ปุ่ม Clear
```

---

## ส่วนที่ 2 — State Management

> 💬 *"ต่อไปมาดูการจัดการ State ของ Component ครับ ในไฟล์ `Home.tsx` บรรทัดที่ 37-48 เราจะเห็น useState และ useRef ต่าง ๆ ที่ใช้เก็บข้อมูลของแอป"*

```typescript
// บรรทัด 37-47 ใน Home.tsx

const [apiUrl, setApiUrl]   = useState<string | null>(null);
//  ^ เก็บ URL ของ Backend API เช่น "http://localhost:8080"
//    ค่าเริ่มต้นเป็น null จนกว่าจะโหลด config สำเร็จ

const [running, setRunning] = useState(false);
//  ^ true = กล้องและ AI กำลังทำงานอยู่
//    false = ระบบหยุดทำงาน

const [results, setResults] = useState<DetectionResult[]>([]);
//  ^ Array ของผลการตรวจจับจาก frame ล่าสุด
//    อัปเดตทุก 800ms จาก polling

const [alerts, setAlerts]   = useState<NgAlert[]>([]);
//  ^ ประวัติ NG Event ทั้งหมด (เก็บสูงสุด 7 รายการล่าสุดใน UI)
//    อัปเดตทุก 2000ms จาก polling

const [health, setHealth]   = useState<"ok" | "error" | "loading">("loading");
//  ^ สถานะการเชื่อมต่อกับ Backend
//    "loading" = กำลังตรวจสอบ
//    "ok"      = เชื่อมต่อสำเร็จ
//    "error"   = เชื่อมต่อไม่ได้

const [streamKey, setStreamKey] = useState(0);
//  ^ ตัวเลขที่ใช้เป็น key ของ <img>
//    เมื่อ increment จะบังคับให้ browser สร้าง HTTP connection ใหม่กับ stream

const audioRef = useRef<HTMLAudioElement | null>(null);
//  ^ เก็บ Audio object สำหรับเล่นเสียงแจ้งเตือน
//    ใช้ useRef แทน useState เพราะไม่ต้องการให้ re-render เมื่อเปลี่ยน

const pollRef      = useRef<...>(null);  // interval ID ของ status poll
const alertPollRef = useRef<...>(null);  // interval ID ของ alert poll
```

### TypeScript Interfaces (บรรทัด 6-24)

> 💬 *"เราได้กำหนด Type สำหรับข้อมูลที่รับมาจาก API ไว้ 2 ตัว"*

```typescript
// ผลการ detect จาก 1 object ใน frame
interface DetectionResult {
  type: "ppe" | "forklift";              // ประเภท: คนสวม PPE หรือ รถโฟล์คลิฟท์
  classification_class?: string;          // เช่น "safety-glasses" / "non-safety-glasses"
  classification_confidence?: number;     // ความมั่นใจของ AI (0.0 – 1.0)
  detection_class?: string;              // class ที่ detect model พบ เช่น "glasses"
  person_id?: number | null;             // หมายเลขคน (P1, P2, ...)
  bbox: number[];                        // พิกัดกรอบ [x1, y1, x2, y2] ใน pixel
}

// 1 เหตุการณ์ NG ที่บันทึกไว้
interface NgAlert {
  timestamp: string;                     // เวลาเกิดเหตุ (ISO-8601)
  filename: string;                      // ชื่อไฟล์ภาพที่บันทึกไว้
  ng_detections: {                       // รายการ detection ที่เป็น NG ในเหตุการณ์นี้
    classification_class: string;
    classification_confidence: number;
    person_id: number | null;
    bbox: number[];
  }[];
}
```

---

## ส่วนที่ 3 — Lifecycle และลำดับการทำงานเมื่อ App เปิด

> 💬 *"ต่อไปจะอธิบายลำดับการทำงานตั้งแต่ผู้ใช้เปิดหน้าเว็บครับ ใช้ useEffect ทั้งหมด 4 ตัว แต่ละตัวทำงานต่อเนื่องกัน"*

```
เปิดหน้าเว็บ
      │
      ▼
[useEffect #1 — บรรทัด 50-55]
GET /config.json  ←── โหลดจาก /public/config.json ของ Next.js
      │
      │  Response: { "API_URL": "http://localhost:8080" }
      ▼
setApiUrl("http://localhost:8080")
      │
      ├─▶ [useEffect #2 — บรรทัด 58-63] (trigger เมื่อ apiUrl เปลี่ยน)
      │   GET {apiUrl}/health
      │       │  Response: { "status": "ok", "model_loaded": true }
      │       ▼
      │   setHealth("ok")  →  Header แสดงไฟเขียว "Server Online"
      │
      └─▶ [useEffect #3 — บรรทัด 95-98] (trigger เมื่อ startPolling เปลี่ยน)
          เรียก startPolling() ซึ่งเปิด 2 Interval พร้อมกัน:
          │
          ├─ Interval A: ทุก 800ms  →  GET /detection/status
          │                              update: running, results
          │
          └─ Interval B: ทุก 2000ms →  GET /detection/alerts?limit=7
                                         update: alerts

[useEffect #4 — บรรทัด 101-112] (trigger เมื่อ ngActive เปลี่ยน)
    ngActive (= มี detection ที่เป็น non-safety อยู่ใน results)
        true  → เล่น /alert.mp3
        false → หยุดเสียง
```

---

## ส่วนที่ 4 — API Calls ทั้งหมด (อย่างละเอียด)

### 4.1 `GET /config.json` — โหลด Config

> 💬 *"Call แรกที่ UI ทำคือโหลด `config.json` จาก public folder ของ Next.js เพื่อรู้ว่า Backend อยู่ที่ URL อะไร แยกออกมาแบบนี้เพื่อที่จะ deploy ที่ environment อื่นได้โดยไม่ต้อง build โค้ดใหม่"*

```
Caller  : useEffect #1 (mount ครั้งแรก)
Method  : GET
URL     : /config.json   (Next.js public folder)
Headers : ไม่มี
Body    : ไม่มี

Response (200 OK):
{
  "API_URL": "http://localhost:8080"
}

Fallback: ถ้า fetch ล้มเหลว → ใช้ "http://localhost:8080" เป็น default
Effect  : setApiUrl(...)  →  trigger health check และ polling
```

---

### 4.2 `GET /health` — ตรวจสอบสถานะ Backend

> 💬 *"หลังจากได้ apiUrl แล้ว ระบบจะทำการ health check ทันที เพื่อบอกผู้ใช้ว่า backend พร้อมใช้งานหรือยัง ถ้า backend ไม่ respond ปุ่ม Start ก็จะถูก disable อยู่"*

```
Caller  : useEffect #2 (เมื่อ apiUrl มีค่า)
Method  : GET
URL     : {apiUrl}/health
Headers : ไม่มี
Body    : ไม่มี

Response (200 OK):
{
  "status": "ok",
  "model_loaded": true
}

Effect:
  r.ok === true  → setHealth("ok")  → ไฟเขียว "Server Online"
  r.ok === false → setHealth("error")
  fetch ล้มเหลว  → setHealth("error") → ไฟแดง "Server Offline" + ปุ่ม Start disabled
```

---

### 4.3 `GET /detection/status` — Polling สถานะ (ทุก 800ms)

> 💬 *"นี่คือ call ที่ถี่ที่สุดในระบบ ทุก 800 มิลลิวินาที UI จะถามว่า AI วิเคราะห์เจออะไรในเฟรมล่าสุดบ้าง แล้วเอาข้อมูลมาอัปเดต list และ status box ทันที"*

```
Caller  : setInterval ใน startPolling() (ทุก 800ms)
Method  : GET
URL     : {apiUrl}/detection/status
Headers : ไม่มี
Body    : ไม่มี

Response (200 OK):
{
  "running": true,
  "results": [
    {
      "type": "ppe",
      "bbox": [120, 45, 280, 310],
      "detection_class": "glasses",
      "detection_confidence": 0.87,
      "classification_class": "non-safety-glasses",
      "classification_confidence": 0.93,
      "person_id": 1
    },
    {
      "type": "ppe",
      "bbox": [320, 60, 480, 320],
      "detection_class": "glasses",
      "detection_confidence": 0.79,
      "classification_class": "safety-glasses",
      "classification_confidence": 0.88,
      "person_id": 2
    }
  ]
}

Effect:
  setRunning(data.running)     → ควบคุมการแสดง stream และ controls
  setResults(data.results)     → อัปเดต Active Detections list
                               → คำนวณ ngActive สำหรับ Status Box และเสียง
```

---

### 4.4 `GET /detection/alerts?limit=7` — Polling ประวัติ NG (ทุก 2000ms)

> 💬 *"ทุก 2 วินาที UI จะดึงประวัติเหตุการณ์ NG ล่าสุด 7 รายการมาแสดงใน Alert Log Panel ด้านขวาล่าง"*

```
Caller  : setInterval ใน startPolling() (ทุก 2000ms)
Method  : GET
URL     : {apiUrl}/detection/alerts?limit=7
Headers : ไม่มี
Body    : ไม่มี

Query Params:
  limit = 7  (จำนวนสูงสุดที่ต้องการ, API รองรับสูงสุด 100)

Response (200 OK):
{
  "running": true,
  "alerts": [
    {
      "timestamp": "2026-03-24T12:30:15.123456",
      "filename": "ng_20260324_123015_123456.jpg",
      "ng_detections": [
        {
          "classification_class": "non-safety-glasses",
          "classification_confidence": 0.94,
          "person_id": 1,
          "bbox": [120, 45, 280, 310]
        }
      ]
    }
    // ... alerts อื่น ๆ
  ]
}

Effect:
  setAlerts(data.alerts)
  → UI แสดงรายการ [...alerts].slice(-7).reverse()
  → เรียงใหม่สุดขึ้นก่อน (index 0 = เก่าสุด, แต่ reverse ก่อนแสดง)
  → timestamp แปลงด้วย fmtTime() → แสดงเป็นเวลาไทย HH:MM:SS
```

---

### 4.5 `POST /detection/start` — เริ่มการทำงาน

> 💬 *"เมื่อผู้ใช้กดปุ่ม Start ระบบจะส่ง POST request ไปที่ `/detection/start` เพื่อสั่งให้ Backend เปิดกล้องและเริ่ม inference loop พร้อมกันนั้นก็ increment `streamKey` เพื่อบังคับให้ browser สร้าง MJPEG connection ใหม่"*

```
Caller  : handleStart() เมื่อผู้ใช้คลิกปุ่ม ▶ Start
          (ปุ่มถูก disabled ถ้า health !== "ok")
Method  : POST
URL     : {apiUrl}/detection/start
Headers : ไม่มี
Body    : ไม่มี
Params  : camera_index = 0 (default จาก config.py)

Response (200 OK):
{
  "status": "started",
  "camera_index": 0
}

Response Error (400 Bad Request):
{
  "detail": "Webcam is already running."
}

Effect (UI side — ไม่รอ response):
  setStreamKey(k => k + 1)  → force re-mount <img> → browser reconnect MJPEG
  setRunning(true)           → แสดง LIVE badge, ปุ่ม Stop
  (ค่า running จริงจะซ้ำจาก polling รอบถัดไป)
```

---

### 4.6 `POST /detection/stop` — หยุดการทำงาน

> 💬 *"เมื่อผู้ใช้กดปุ่ม Stop ระบบจะส่ง POST ไปหยุดกล้องและ clear ผลลัพธ์ออกจาก state ทันที โดยไม่ต้องรอ polling รอบถัดไป"*

```
Caller  : handleStop() เมื่อผู้ใช้คลิกปุ่ม ■ Stop
Method  : POST
URL     : {apiUrl}/detection/stop
Headers : ไม่มี
Body    : ไม่มี

Response (200 OK):
{
  "status": "stopped"
}

Response Error (400 Bad Request):
{
  "detail": "Webcam is not running."
}

Effect (UI side):
  setRunning(false)   → ซ่อน stream, แสดง "No Signal" placeholder
  setResults([])      → ล้าง Active Detections list ทันที
                      → ngActive = false → หยุดเสียง, Status Box กลับเป็น OK
```

---

### 4.7 `GET /detection/stream` — MJPEG Video Stream

> 💬 *"นี่คือ call ที่พิเศษที่สุด เพราะไม่ใช่ JSON แต่เป็น MJPEG stream ซึ่ง browser จะเปิด HTTP connection ค้างไว้แล้ว Backend จะส่ง JPEG frame มาเรื่อย ๆ browser จะ render ทันทีเหมือนดูวีดิโอ"*

```
Caller  : <img key={streamKey} src={`${apiUrl}/detection/stream`}>
          Rendered ใน JSX เมื่อ running === true && apiUrl !== null
Method  : GET
URL     : {apiUrl}/detection/stream
Protocol: HTTP/1.1 — multipart/x-mixed-replace; boundary=frame

Response format (Streaming — ไม่ปิด connection):
--frame
Content-Type: image/jpeg

[JPEG binary data]
--frame
Content-Type: image/jpeg

[JPEG binary data]
...  (ต่อเนื่องไปเรื่อย ๆ ที่ ~30 FPS)

FPS     : settings.STREAM_FPS (default 30)
Encoding: เฟรมจาก webcam → draw_results() วาด bounding box → imencode(".jpg")

เมื่อ running = false:
  → <img> ถูก unmount จาก DOM
  → browser ปิด HTTP connection อัตโนมัติ
  → backend ออกจาก frame_generator() loop

streamKey เพิ่มขึ้น → React unmount แล้ว mount <img> ใหม่
  → browser เปิด HTTP connection ใหม่ → ได้ stream ต่อเนื่องไม่มีค้าง
```

---

### 4.8 `DELETE /detection/alerts` — ล้างประวัติ NG

> 💬 *"ปุ่ม Clear จะปรากฏขึ้นมาเมื่อมี alert อยู่ใน log เมื่อผู้ใช้กด จะส่ง DELETE request ไปล้างประวัติที่ Backend และ clear state ใน UI ทันที"*

```
Caller  : handleClearAlerts() เมื่อผู้ใช้คลิกปุ่ม Clear
          (ปุ่มแสดงเมื่อ alerts.length > 0)
Method  : DELETE
URL     : {apiUrl}/detection/alerts
Headers : ไม่มี
Body    : ไม่มี

Response (200 OK):
{
  "status": "cleared"
}

Effect (UI side):
  setAlerts([])  → ล้าง Alert Log ใน UI ทันที
                 → Backend ก็ clear memory ด้วย
```

---

## ส่วนที่ 5 — Visual Logic และ Derived State

> 💬 *"ต่อไปมาดู Logic ที่ควบคุมการแสดงผลครับ ค่าที่แสดงบนหน้าจอทุกอย่าง คำนวณมาจาก results ที่ได้จาก polling"*

### ฟังก์ชัน Helper

```typescript
// บรรทัด 27-33
function fmtTime(iso: string) {
  //  แปลง ISO timestamp → เวลาแบบ HH:MM:SS ภาษาไทย
  return new Date(iso).toLocaleTimeString("th-TH", { hour12: false });
}

function isNG(r: DetectionResult) {
  //  ตรวจว่า detection นี้ "ไม่ปลอดภัย" หรือไม่
  //  เงื่อนไข: เป็น type "ppe" และ classification_class มีคำว่า "non-safety"
  return r.type === "ppe" && r.classification_class?.includes("non-safety");
}
```

### Derived Values (คำนวณก่อน render — บรรทัด 45, 136-137)

```typescript
const ngActive = results.some(isNG);
//  true ถ้ามีคนสักคนที่ไม่ได้ใส่อุปกรณ์ความปลอดภัย
//  ใช้ควบคุม: Status Box, สีขอบ, เสียงแจ้งเตือน

const ngCount = results.filter(isNG).length;
//  จำนวน detection ที่เป็น NG → แสดงเป็น Chip "NG ×N"

const okCount = results.filter(r => r.type === "ppe" && !isNG(r)).length;
//  จำนวน detection ที่เป็น OK → แสดงเป็น Chip "OK ×N"
```

### Status Box Logic

```
ngActive === true:
  → border สีแดง (--ng)
  → ตัวเลข "NG" สีแดง ขนาด 56px
  → ข้อความ "⚠ Non-Safety Detected"
  → animation pulse

ngActive === false && running === true:
  → border สีเขียว (--ok)
  → ตัวเลข "OK" สีเขียว
  → ข้อความ "All Clear"

ngActive === false && running === false:
  → border สีเขียว
  → ตัวเลข "OK"
  → ข้อความ "Standby"
```

### Sound Alert Logic (บรรทัด 101-112)

```typescript
useEffect(() => {
  if (ngActive) {
    // สร้าง Audio object ครั้งแรกที่เกิด NG (lazy initialization)
    if (!audioRef.current) {
      audioRef.current = new Audio("/alert.mp3");
      audioRef.current.loop = false;      // เล่นแค่ครั้งเดียว
    }
    audioRef.current.currentTime = 0;    // rewind ก่อนเล่น (กรณีเล่นซ้ำ)
    audioRef.current.play().catch(() => {}); // silent catch (browser autoplay policy)
  } else {
    audioRef.current?.pause();           // หยุดเสียงเมื่อไม่มี NG
  }
}, [ngActive]);  // trigger เมื่อ ngActive เปลี่ยนเท่านั้น
```

---

## ส่วนที่ 6 — Backend Pipeline (3 ขั้นตอน)

> 💬 *"ฝั่ง Backend ใน `detection.py` เมื่อได้รับเฟรมจากกล้อง จะประมวลผล AI แบบ 3 ขั้นตอนต่อเนื่องกัน"*

```
Frame จากกล้อง (webcam)
        │
        ▼
┌───────────────────────────────────────────────────────┐
│  Stage 1: Person Detection                            │
│  Model: YOLOWorld (yolov8s-worldv2.pt)                │
│  Class: "person"  Threshold: conf ≥ 0.5              │
│  Output: bounding box ของแต่ละคน [x1,y1,x2,y2]       │
│  (ถ้าเจอ "forklift" → บันทึกแยก ข้ามไป Stage 2 เลย)   │
└─────────────────┬─────────────────────────────────────┘
                  │  crop พื้นที่คนแต่ละคน
                  ▼
┌───────────────────────────────────────────────────────┐
│  Stage 2: PPE Detection (ในพื้นที่ crop ของคน)        │
│  Model: YOLO (ppe.pt)                                 │
│  Class: "glasses"  Threshold: conf ≥ 0.5              │
│  NMS: IoU threshold 0.5 (กรอง bbox ซ้ำซ้อน)           │
│  Output: bbox ของแว่นตาในพื้นที่ crop                  │
└─────────────────┬─────────────────────────────────────┘
                  │  crop พื้นที่แว่นตา
                  ▼
┌───────────────────────────────────────────────────────┐
│  Stage 3: Classification                              │
│  Model: YOLO Classify (classify.pt)                   │
│  Classes: "safety-glasses" | "non-safety-glasses"     │
│  Threshold: conf ≥ 0.5                                │
│  Output: class + confidence                           │
└─────────────────┬─────────────────────────────────────┘
                  │
                  ▼
        บันทึก result ลง latest_results
        (ถ้า class = "non-safety-*"):
          → บันทึกภาพ Original + Annotated ลง disk
          → เพิ่มเข้า ng_alerts list (สูงสุด 100 รายการ)
```

---

## ส่วนที่ 7 — สรุป API Endpoints ทั้งหมด

| Method | Endpoint | เรียกจาก | ความถี่ | หน้าที่ |
|--------|----------|----------|---------|---------|
| GET | `/config.json` | useEffect mount | 1 ครั้ง | โหลด API URL |
| GET | `/health` | useEffect (apiUrl) | 1 ครั้ง | ตรวจสอบ Backend |
| GET | `/detection/status` | setInterval | ทุก 800ms | ดึงผล detection ล่าสุด |
| GET | `/detection/alerts?limit=7` | setInterval | ทุก 2000ms | ดึงประวัติ NG |
| POST | `/detection/start` | ปุ่ม Start | on-demand | เปิดกล้อง + เริ่ม AI |
| POST | `/detection/stop` | ปุ่ม Stop | on-demand | ปิดกล้อง |
| GET | `/detection/stream` | `<img src>` | streaming | MJPEG video feed |
| DELETE | `/detection/alerts` | ปุ่ม Clear | on-demand | ล้างประวัติ NG |

---

## ส่วนที่ 8 — Data Flow แบบ Sequence Diagram

```
User              UI (Next.js)           Backend (FastAPI)        AI Models
 │                     │                        │                      │
 │   เปิดหน้าเว็บ        │                        │                      │
 │──────────────────►  │                        │                      │
 │                     │── GET /config.json ──► │                      │
 │                     │◄── { API_URL } ────── │                      │
 │                     │                        │                      │
 │                     │── GET /health ────────►│                      │
 │                     │◄── { status: "ok" } ──│                      │
 │                     │                        │                      │
 │                     │ [เริ่ม poll 800ms]      │                      │
 │                     │── GET /status ─────── ►│                      │
 │                     │◄── { running:false } ──│                      │
 │                     │                        │                      │
 │   กด Start           │                        │                      │
 │──────────────────►  │                        │                      │
 │                     │── POST /start ─────── ►│                      │
 │                     │                        │── open webcam        │
 │                     │                        │── load models ──────►│
 │                     │◄── { status: "started"}│◄── models ready ────│
 │                     │                        │                      │
 │                     │── GET /stream ────────►│                      │
 │                     │◄══ MJPEG frames ══════│◄══ predict_frame() ══│
 │◄══ แสดง video ══════│                        │ (ทุก frame)           │
 │                     │── GET /status ─────── ►│                      │
 │◄── Detection list ──│◄── { results: [...] } ─│                      │
 │                     │                        │                      │
 │   (เมื่อเกิด NG)      │                        │── บันทึกภาพ         │
 │                     │── GET /alerts ─────── ►│                      │
 │◄── Alert log ───────│◄── { alerts: [...] } ──│                      │
 │◄── 🔊 เสียงแจ้งเตือน  │                        │                      │
 │                     │                        │                      │
 │   กด Stop            │                        │                      │
 │──────────────────►  │                        │                      │
 │                     │── POST /stop ──────── ►│── ปิดกล้อง           │
 │                     │◄── { status: "stopped"}│                      │
 │◄── No Signal ───────│ (stream disconnected)  │                      │
```
