import cv2
import time

cap = cv2.VideoCapture(0)

cap.set(cv2.CAP_PROP_FRAME_WIDTH, 10000)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 10000)

frame_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
frame_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
fps = 30.0

print(f"บันทึกที่ความละเอียด: {frame_width} x {frame_height}")

fourcc = cv2.VideoWriter_fourcc(*'XVID')
out = cv2.VideoWriter('safety-glass.avi', fourcc, fps, (frame_width, frame_height))

start_time = time.time()
duration = 10 

while True:
    ret, frame = cap.read()
    if ret:
        frame = cv2.flip(frame, 1) 
        out.write(frame)
        
        preview = cv2.resize(frame, (640, 360)) 
        cv2.imshow('Recording (High Res)...', preview)
        
        if time.time() - start_time > duration:
            break
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break
    else:
        break

cap.release()
out.release()
cv2.destroyAllWindows()