import cv2
import os

video_path = 'safety-glass.avi' 
output_folder = 'safety-glass'

if not os.path.exists(output_folder):
    os.makedirs(output_folder)

cap = cv2.VideoCapture(video_path)
frame_count = 0

print(f"กำลังเริ่มแปลงวิดีโอจาก: {video_path}")

while True:
    ret, frame = cap.read()
    
    if not ret:
        break
    
    file_name = f"frame_{frame_count:04d}.jpg"
    file_path = os.path.join(output_folder, file_name)
    
    cv2.imwrite(file_path, frame)
    
    frame_count += 1
    if frame_count % 30 == 0:
        print(f"บันทึกไปแล้ว {frame_count} ภาพ...")

cap.release()
print(f"เสร็จเรียบร้อย! ทั้งหมด {frame_count} ภาพ เก็บไว้ในโฟลเดอร์ '{output_folder}'")