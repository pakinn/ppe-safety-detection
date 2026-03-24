from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse, Response  
import asyncio

from config import settings
from detection import TwoStageDetector, WebcamManager

#  App lifespan — load models once at startup
detector: TwoStageDetector
webcam: WebcamManager

@asynccontextmanager
async def lifespan(app: FastAPI):
    global detector, webcam
    print("[Startup] Loading models...")
    detector = TwoStageDetector()
    webcam = WebcamManager(detector)
    print("[Startup] Ready.")
    yield
    print("[Shutdown] Stopping webcam...")
    webcam.stop()

app = FastAPI(
    title="PPE Detection API",
    description="Real-time PPE detection via webcam using a 3-stage YOLO pipeline.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],  
    allow_methods=["*"],
    allow_headers=["*"],
)

#  Routes
@app.get("/sw.js", include_in_schema=False)
def service_worker():
    return Response(status_code=204)

@app.post("/detection/start", summary="Start webcam detection")
def start_detection(camera_index: int = settings.CAMERA_INDEX):
    if webcam.is_running:
        raise HTTPException(status_code=400, detail="Webcam is already running.")
    try:
        webcam.start(camera_index=camera_index)
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))
    return {"status": "started", "camera_index": camera_index}

@app.post("/detection/stop", summary="Stop webcam detection")
def stop_detection():
    if not webcam.is_running:
        raise HTTPException(status_code=400, detail="Webcam is not running.")
    webcam.stop()
    return {"status": "stopped"}

@app.get("/detection/status", summary="Get current detection status and latest results")
def detection_status():
    return {
        "running": webcam.is_running,
        "results": webcam.get_latest_results() if webcam.is_running else [],
    }

@app.get(
    "/detection/stream",
    summary="MJPEG stream with bounding-box overlays",
    response_class=StreamingResponse,
)
async def detection_stream():
    if not webcam.is_running:
        raise HTTPException(status_code=400, detail="Webcam is not running. Call /detection/start first.")

    async def frame_generator():
        boundary = b"--frame\r\nContent-Type: image/jpeg\r\n\r\n"
        while webcam.is_running:
            jpeg = webcam.get_annotated_jpeg()
            if jpeg:
                yield boundary + jpeg + b"\r\n"
            await asyncio.sleep(1 / settings.STREAM_FPS)

    return StreamingResponse(
        frame_generator(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )

@app.get("/health", summary="Health check")
def health():
    return {"status": "ok", "model_loaded": detector is not None}

@app.get("/detection/alerts", summary="Get latest NG alerts")
def get_ng_alerts(limit: int = 20):
    limit = min(limit, 100)
    return {
        "running": webcam.is_running,
        "alerts": webcam.get_ng_alerts(limit=limit),
    }

@app.delete("/detection/alerts", summary="Clear NG alerts")
def clear_ng_alerts():
    webcam.clear_ng_alerts()
    return {"status": "cleared"}

# Serve Next.js static
# static_path = Path("./out")
# if static_path.exists():
#     app.mount("/_next", StaticFiles(directory="./out/_next"), name="next-static")

#     @app.get("/{full_path:path}")
#     async def serve_nextjs(full_path: str):
#         if not full_path or full_path.startswith("api/"):
#             return FileResponse(static_path / "index.html")
#         file_path = static_path / full_path
#         if file_path.is_file():
#             return FileResponse(file_path)
#         html_path = static_path / f"{full_path}.html"
#         if html_path.is_file():
#             return FileResponse(html_path)
#         return FileResponse(static_path / "index.html")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8080, reload=True)