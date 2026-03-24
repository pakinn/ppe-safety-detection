import os
import cv2

def crop_objects(input_folder, output_base):
    categories = ['non-safety', 'safety-glass']
    for cat in categories:
        os.makedirs(os.path.join(output_base, cat), exist_ok=True)

    for filename in os.listdir(input_folder):
        if filename.lower().endswith(('.jpg', '.jpeg', '.png')):
            img_path = os.path.join(input_folder, filename)
            txt_path = os.path.join(input_folder, os.path.splitext(filename)[0] + '.txt')

            if not os.path.exists(txt_path):
                continue

            if filename.startswith('non-safety'):
                save_dir = os.path.join(output_base, 'non-safety')
            elif filename.startswith('safety_glass'):
                save_dir = os.path.join(output_base, 'safety-glass')
            else:
                continue 

            img = cv2.imread(img_path)
            if img is None: continue
            h, w, _ = img.shape

            with open(txt_path, 'r') as f:
                lines = f.readlines()

            for i, line in enumerate(lines):
                data = line.strip().split()
                if len(data) < 5: continue

                _, x_c, y_c, bw, bh = map(float, data)
                
                x1 = int((x_c - bw/2) * w)
                y1 = int((y_c - bh/2) * h)
                x2 = int((x_c + bw/2) * w)
                y2 = int((y_c + bh/2) * h)

                x1, y1 = max(0, x1), max(0, y1)
                x2, y2 = min(w, x2), min(h, y2)

                crop_img = img[y1:y2, x1:x2]
                if crop_img.size > 0:
                    save_name = f"{os.path.splitext(filename)[0]}_crop_{i}.jpg"
                    cv2.imwrite(os.path.join(save_dir, save_name), crop_img)

    print("ดำเนินการเสร็จสิ้น!")

input_path = r'Data' 
output_path = r'Crop_Image'       
crop_objects(input_path, output_path)