import cv2
import numpy as np
from PIL import Image
import os
import database as db
import sqlite3
from datetime import datetime, timedelta
import time 

# Camera source config file se padhna
def get_camera_source():
    try:
        with open("camera_config.txt", "r") as f:
            source = f.read().strip()
            # Agar number hai (e.g. 0 or 1) to int banao, warna URL rehne do
            return int(source) if source.isdigit() else source
    except FileNotFoundError:
        return 0 # Default laptop camera

# --- 1. Face Capture Logic (Browser Stream) ---
def generate_capture_frames(enrollment):
    dataset_path = f"dataset/{enrollment}"
    os.makedirs(dataset_path, exist_ok=True)
    
    # Haarcascade file load karna
    face_cascade = cv2.CascadeClassifier("haarcascade_frontalface_default.xml")
    cap = cv2.VideoCapture(get_camera_source())
    
    if not cap.isOpened():
        print("Error: Camera nahi khul raha.")
        return

    count = 0
    while count < 100:
        ret, frame = cap.read()
        if not ret:
            break
        
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = face_cascade.detectMultiScale(gray, 1.3, 5)
        
        if len(faces) > 0:
            (x, y, w, h) = faces[0]
            # Face crop karke save karo
            face_img = gray[y:y + h, x:x + w]
            cv2.imwrite(f"{dataset_path}/{count + 1}.jpg", face_img)
            count += 1
            
            # Box banao
            cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 255, 0), 2)
            
        cv2.putText(frame, f"Captured: {count}/100", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
        
        # Frame ko browser bhejo
        ret_enc, buffer = cv2.imencode('.jpg', frame)
        frame_bytes = buffer.tobytes()
        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')
        
    cap.release()

# --- 2. Train Model Logic ---
def train_model():
    data_path = 'dataset'
    if not os.path.exists(data_path):
        return False, "Dataset folder nahi mila."

    recognizer = cv2.face.LBPHFaceRecognizer_create()
    detector = cv2.CascadeClassifier("haarcascade_frontalface_default.xml")
    faces, ids = [], []
    label_map = {} 

    # Database se Student ID aur Enrollment match karo
    try:
        conn = db.get_db()
        students = conn.execute('SELECT id, enrollment FROM Student').fetchall()
        if not students:
            return False, "Database me koi student nahi hai."
        for student in students:
            label_map[student['enrollment']] = student['id']
    except Exception as e:
        return False, f"Database error: {e}"
    finally:
        if conn: conn.close()

    # Dataset read karo
    for folder in os.listdir(data_path):
        folder_path = os.path.join(data_path, folder)
        if not os.path.isdir(folder_path) or folder not in label_map:
            continue
            
        numeric_id = label_map[folder] # Database ID use karenge
        
        for filename in os.listdir(folder_path):
            img_path = os.path.join(folder_path, filename)
            try:
                pil_img = Image.open(img_path).convert('L')
                img_np = np.array(pil_img, 'uint8')
                detected_faces = detector.detectMultiScale(img_np)
                
                for (x, y, w, h) in detected_faces:
                    faces.append(img_np[y:y + h, x:x + w])
                    ids.append(numeric_id)
            except Exception:
                continue

    if not faces:
        return False, "Train karne ke liye faces nahi mile."

    os.makedirs("trainer", exist_ok=True)
    recognizer.train(faces, np.array(ids))
    recognizer.save("trainer/trainer.yml")
    
    return True, f"Training complete on {len(ids)} faces."

# --- 3. Attendance Marking Class ---
class AttendanceMarker:
    def __init__(self):
        self.face_cascade = cv2.CascadeClassifier("haarcascade_frontalface_default.xml")
        self.recognizer = cv2.face.LBPHFaceRecognizer_create()
        self.cap = None
        self.load_model()
        self.load_student_data()
        self.load_timetable()
        self.recently_marked = {} # Spam rokne ke liye

    def load_model(self):
        if os.path.exists("trainer/trainer.yml"):
            self.recognizer.read("trainer/trainer.yml")
        else:
            raise FileNotFoundError("trainer.yml nahi mila. Pehle train karo.")

    def load_student_data(self):
        self.student_map = {} 
        conn = db.get_db()
        students = conn.execute('SELECT id, name, enrollment FROM Student').fetchall()
        for s in students:
            self.student_map[s['id']] = {'name': s['name'], 'enrollment': s['enrollment']}
        conn.close()

    def load_timetable(self):
        self.timetable = {}
        conn = db.get_db()
        entries = conn.execute('SELECT day, start_time, end_time, subject FROM Timetable').fetchall()
        conn.close()
        for e in entries:
            day = e['day'].lower()
            if day not in self.timetable:
                self.timetable[day] = []
            try:
                self.timetable[day].append({
                    'start': datetime.strptime(e['start_time'], '%H:%M').time(),
                    'end': datetime.strptime(e['end_time'], '%H:%M').time(),
                    'subject': e['subject']
                })
            except ValueError:
                continue 
                
    def get_current_subject(self, now):
        day_str = now.strftime('%A').lower()
        time_now = now.time()
        
        if day_str in self.timetable:
            for slot in self.timetable[day_str]:
                if slot['start'] <= time_now <= slot['end']:
                    return slot['subject']
        return None 

    def mark_in_db(self, student_id, subject):
        now = datetime.now()
        date_str = now.strftime('%Y-%m-%d')
        time_str = now.strftime('%H:%M:%S')
        
        # Check: Kya abhi thodi der pehle mark hua hai?
        if student_id in self.recently_marked:
            last_time = self.recently_marked[student_id]
            if (now - last_time) < timedelta(minutes=10):
                return f"Already Marked: {self.student_map[student_id]['name']}"
        
        conn = db.get_db()
        try:
            # Check: Kya aaj is subject ki attendance lag chuki hai?
            exists = conn.execute(
                'SELECT 1 FROM Attendance WHERE student_id = ? AND date = ? AND subject = ?',
                (student_id, date_str, subject)
            ).fetchone()
            
            if exists:
                conn.close()
                self.recently_marked[student_id] = now
                return f"Already Marked: {self.student_map[student_id]['name']}"

            # Insert attendance
            conn.execute(
                'INSERT INTO Attendance (student_id, date, time, subject) VALUES (?, ?, ?, ?)',
                (student_id, date_str, time_str, subject)
            )
            conn.commit()
            self.recently_marked[student_id] = now
            return f"MARKED: {self.student_map[student_id]['name']} ({subject})"
        except Exception as e:
            return f"DB Error: {e}"
        finally:
            if conn: conn.close()

    def get_video_frames(self):
        self.cap = cv2.VideoCapture(get_camera_source())
        if not self.cap.isOpened():
            raise IOError("Cannot open camera.")
            
        marked_time = None 
            
        while True:
            # --- Auto-Stop Logic ---
            if marked_time and (time.time() - marked_time) > 4:
                # 4 second baad loop tod do
                break 

            ret, frame = self.cap.read()
            if not ret:
                break

            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = self.face_cascade.detectMultiScale(gray, 1.2, 5)
            
            now = datetime.now()
            current_subject = self.get_current_subject(now)
            status_text = f"{now.strftime('%H:%M:%S')} | No Class"
            if current_subject:
                status_text = f"{now.strftime('%H:%M:%S')} | Subject: {current_subject}"
            
            for (x, y, w, h) in faces:
                roi_gray = gray[y:y + h, x:x + w]
                id_, confidence = self.recognizer.predict(roi_gray)
                
                label = "Unknown"
                color = (0, 0, 255) # Red

                # Confidence Threshold (85 kar diya hai lenient hone ke liye)
                if confidence < 85:
                    if id_ in self.student_map:
                        name = self.student_map[id_]['name']
                        label = f"{name} ({int(confidence)}%)"
                        color = (0, 255, 0) # Green
                        
                        if current_subject:
                            result_text = self.mark_in_db(id_, current_subject)
                            status_text = result_text # Screen pe status dikhao
                            
                            # Timer shuru karo agar nayi attendance lagi
                            if "MARKED:" in result_text and marked_time is None:
                                marked_time = time.time() 
                        else:
                            status_text = f"Hi {name} (No class now)"
                    else:
                        label = f"Unknown ID: {id_}"
                
                cv2.rectangle(frame, (x, y), (x + w, y + h), color, 2)
                cv2.putText(frame, label, (x, y - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)

            # Footer Status Bar
            cv2.putText(frame, status_text, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 2) # Shadow
            cv2.putText(frame, status_text, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 1)

            ret, buffer = cv2.imencode('.jpg', frame)
            frame_bytes = buffer.tobytes()
            
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')
            
        self.release_camera()
            
    def release_camera(self):
        if self.cap:
            self.cap.release()
            self.cap = None