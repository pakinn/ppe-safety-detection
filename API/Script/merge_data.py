import os
import shutil

folders = {
    'non-safety': 'non-safety',
    'safety-glass': 'safety_glass'
}
output_folder = 'merged_dataset'

if not os.path.exists(output_folder):
    os.makedirs(output_folder)

print("--- เริ่มต้นการรวมไฟล์ ---")

for folder_name, prefix in folders.items():
    if not os.path.exists(folder_name):
        print(f"⚠️ ไม่พบโฟลเดอร์: {folder_name} (ข้าม...)")
        continue
    
    files = [f for f in os.listdir(folder_name) if f.endswith('.jpg')]
    
    count = 0
    for file_name in files:
        base_name = os.path.splitext(file_name)[0]
        
        new_base_name = f"{prefix}_{base_name}"
        
        extensions = ['.jpg', '.txt']
        
        found_pair = True
        for ext in extensions:
            old_path = os.path.join(folder_name, base_name + ext)
            new_path = os.path.join(output_folder, new_base_name + ext)
            
            if os.path.exists(old_path):
                shutil.copy2(old_path, new_path) 
            else:
                if ext == '.txt':
                    print(f"📌 คำเตือน: ไม่พบไฟล์ Label สำหรับ {file_name}")
        
        count += 1

    print(f"✅ รวมไฟล์จาก {folder_name} สำเร็จ: {count} คู่")

print(f"\n--- เรียบร้อย! ไฟล์ทั้งหมดถูกรวมไว้ที่: {output_folder} ---")