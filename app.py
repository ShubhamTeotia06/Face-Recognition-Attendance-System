from flask import Flask, render_template, request, redirect, url_for, session, flash, Response, send_file
import database as db
import sqlite3
import model 
import pandas as pd
from datetime import datetime, timedelta
import os
import io

app = Flask(__name__)
# Security ke liye secret key
app.config['SECRET_KEY'] = 'your_super_secret_key_12345'

# --- 1. Model Initialize Karna ---
try:
    attendance_marker = model.AttendanceMarker()
except Exception as e:
    print(f"WARNING: Model load error: {e}. (Shayad trainer.yml nahi bana abhi)")
    attendance_marker = None

# --- 2. Main Routes ---

@app.route('/')
def index():
    return render_template('index.html')

# --- 3. Unified Login Logic ---
# --- UNIFIED LOGIN ROUTE (UPDATED FIX) ---
@app.route('/login/<role>', methods=['GET', 'POST'])
def login(role):
    # Bug Fix: Agar koi user pehle se login hai
    if 'user' in session:
        # Check karo ki kya wo same role ke liye login karne aaya hai?
        if session['role'] == role:
            # Haan, same banda hai -> Dashboard bhejo
            if role == 'admin': return redirect(url_for('admin_dashboard'))
            if role == 'teacher': return redirect(url_for('teacher_dashboard'))
            if role == 'student': return redirect(url_for('student_dashboard'))
        else:
            # Nahi, Admin hoke Teacher login khol raha hai -> Purana session uda do (Auto Logout)
            session.clear()
    
    # ... Baaki code same rahega ...
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        conn = db.get_db()
        user = conn.execute(
            'SELECT * FROM User WHERE username = ? AND role = ?', 
            (username, role)
        ).fetchone()
        
        if user and user['password'] == password:
            session['user'] = user['username']
            session['user_id'] = user['id']
            session['role'] = user['role']
            
            if role == 'student':
                student = conn.execute('SELECT id, enrollment FROM Student WHERE user_id = ?', (user['id'],)).fetchone()
                if student:
                    session['student_id'] = student['id']
                    session['enrollment'] = student['enrollment']
                return redirect(url_for('student_dashboard'))
            
            elif role == 'teacher':
                teacher = conn.execute('SELECT subject, name FROM Teacher WHERE user_id = ?', (user['id'],)).fetchone()
                if teacher:
                    session['subject'] = teacher['subject']
                    session['teacher_name'] = teacher['name']
                return redirect(url_for('teacher_dashboard'))
            
            else: # Admin
                return redirect(url_for('admin_dashboard'))
        else:
            flash(f'Invalid {role.capitalize()} credentials.', 'error')

    return render_template('login.html', role=role)

@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out successfully.', 'success')
    return redirect(url_for('index'))

# --- 4. Dashboards ---

@app.route('/admin_dashboard')
def admin_dashboard():
    if session.get('role') != 'admin': return redirect(url_for('index'))
    return render_template('admin_dashboard.html')

@app.route('/teacher_dashboard')
def teacher_dashboard():
    if session.get('role') != 'teacher': return redirect(url_for('index'))
    
    subject = session.get('subject') # Teacher ka subject
    conn = db.get_db()
    today = datetime.now()
    
    # --- Stats Calculation ---
    
    # 1. Total bache
    total_students = conn.execute('SELECT COUNT(*) FROM Student').fetchone()[0]
    
    # 2. Aaj is subject ki kitni class hain
    day_str = today.strftime('%A').lower()
    classes_today = conn.execute(
        'SELECT COUNT(*) FROM Timetable WHERE subject = ? AND day = ?', 
        (subject, day_str)
    ).fetchone()[0]
    
    # 3. Aaj kitne bache aaye (Attendance count)
    date_str = today.strftime('%Y-%m-%d')
    present_today = conn.execute(
        'SELECT COUNT(*) FROM Attendance WHERE subject = ? AND date = ?', 
        (subject, date_str)
    ).fetchone()[0]
    
    # 4. Recent Logs (Last 10 entries)
    recent_logs = conn.execute("""
        SELECT s.name, s.enrollment, a.date, a.time 
        FROM Attendance a
        JOIN Student s ON s.id = a.student_id
        WHERE a.subject = ?
        ORDER BY a.date DESC, a.time DESC LIMIT 10
    """, (subject,)).fetchall()
    
    conn.close()
    
    return render_template('teacher_dashboard.html', 
                           subject=subject,
                           total_students=total_students,
                           classes_today=classes_today,
                           present_today=present_today,
                           recent_logs=recent_logs)

@app.route('/student_dashboard')
def student_dashboard():
    if session.get('role') != 'student': return redirect(url_for('index'))
    
    student_id = session.get('student_id')
    conn = db.get_db()
    
    # Summary
    summary = conn.execute("""
        SELECT subject, COUNT(*) as present_count
        FROM Attendance
        WHERE student_id = ?
        GROUP BY subject
    """, (student_id,)).fetchall()
    
    # Date Filter Logic
    today = datetime.now()
    selected_range = request.args.get('range', '7days')
    params = [student_id]
    query = "SELECT date, time, subject FROM Attendance WHERE student_id = ?"
    
    if selected_range == 'today':
        query += " AND date = ?"
        params.append(today.strftime('%Y-%m-%d'))
    elif selected_range == '7days':
        query += " AND date >= ?"
        params.append((today - timedelta(days=7)).strftime('%Y-%m-%d'))
    elif selected_range == '30days':
        query += " AND date >= ?"
        params.append((today - timedelta(days=30)).strftime('%Y-%m-%d'))
    
    query += " ORDER BY date DESC, time DESC"
    attendance_log = conn.execute(query, params).fetchall()
    conn.close()
    
    return render_template('student_dashboard.html', 
                           summary=summary, 
                           attendance_log=attendance_log, 
                           selected_range=selected_range)

# --- 5. Admin Features ---

# A. Register Student
@app.route('/register', methods=['GET', 'POST'])
def register_student():
    if session.get('role') != 'admin': return redirect(url_for('index'))

    if request.method == 'POST':
        name = request.form['name']
        enrollment = request.form['enrollment']
        course = request.form['course']
        
        conn = db.get_db()
        try:
            # Login Account (Pass: 12345)
            cursor = conn.execute(
                "INSERT INTO User (username, password, role) VALUES (?, ?, 'student')", 
                (enrollment, '12345')
            )
            user_id = cursor.lastrowid
            
            # Profile
            conn.execute(
                "INSERT INTO Student (user_id, name, enrollment, course) VALUES (?, ?, ?, ?)", 
                (user_id, name, enrollment, course)
            )
            conn.commit()
            flash(f'Student {name} registered.', 'success')
            return redirect(url_for('capture_faces', enrollment=enrollment))
            
        except sqlite3.IntegrityError:
            flash(f'Enrollment ID already exists.', 'error')
        except Exception as e:
            flash(f'Error: {e}', 'error')
        finally:
            if conn: conn.close()
            
    return render_template('register_student.html')

# B. Register Teacher (YEH WALA MISSING THA PEHLE)
@app.route('/register_teacher', methods=['GET', 'POST'])
def register_teacher():
    if session.get('role') != 'admin': return redirect(url_for('index'))

    if request.method == 'POST':
        name = request.form['name']
        username = request.form['username']
        password = request.form['password']
        subject = request.form['subject']
        
        conn = db.get_db()
        try:
            # Login Account
            cursor = conn.execute(
                "INSERT INTO User (username, password, role) VALUES (?, ?, 'teacher')", 
                (username, password)
            )
            user_id = cursor.lastrowid
            
            # Profile
            conn.execute(
                "INSERT INTO Teacher (user_id, name, subject) VALUES (?, ?, ?)", 
                (user_id, name, subject)
            )
            conn.commit()
            flash(f'Teacher {name} ({subject}) registered.', 'success')
            return redirect(url_for('admin_dashboard'))
            
        except sqlite3.IntegrityError:
            flash('Username already exists.', 'error')
        except Exception as e:
            flash(f'Error: {e}', 'error')
        finally:
            if conn: conn.close()
            
    return render_template('register_teacher.html')

# --- 6. Camera & Training ---

@app.route('/capture/<enrollment>')
def capture_faces(enrollment):
    if session.get('role') != 'admin': return redirect(url_for('index'))
    return render_template('capture_faces.html', enrollment=enrollment)

@app.route('/video_feed_capture/<enrollment>')
def video_feed_capture(enrollment):
    if session.get('role') != 'admin': return redirect(url_for('index'))
    return Response(model.generate_capture_frames(enrollment), 
                    mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/train', methods=['POST'])
def train_model():
    if session.get('role') != 'admin': return redirect(url_for('index'))
    
    success, msg = model.train_model()
    if success:
        flash(msg, 'success')
    else:
        flash(msg, 'error')
    return redirect(url_for('admin_dashboard'))

# --- 7. Timetable Logic ---

@app.route('/timetable', methods=['GET', 'POST'])
def timetable():
    if session.get('role') != 'admin': return redirect(url_for('index'))
    
    conn = db.get_db()
    if request.method == 'POST':
        try:
            day = request.form['day'].lower()
            start = request.form['start_time']
            end = request.form['end_time']
            subject = request.form['subject']
            
            conn.execute(
                "INSERT INTO Timetable (day, start_time, end_time, subject) VALUES (?, ?, ?, ?)",
                (day, start, end, subject)
            )
            conn.commit()
            flash('Timetable entry added.', 'success')
        except Exception as e:
            flash(f'Error: {e}', 'error')
            
    entries = conn.execute("SELECT * FROM Timetable ORDER BY day, start_time").fetchall()
    conn.close()
    return render_template('timetable.html', entries=entries)

@app.route('/timetable/delete/<int:id>', methods=['POST'])
def delete_timetable(id):
    if session.get('role') != 'admin': return redirect(url_for('index'))
    conn = db.get_db()
    conn.execute("DELETE FROM Timetable WHERE id=?", (id,))
    conn.commit()
    conn.close()
    return redirect(url_for('timetable'))

@app.route('/timetable/edit/<int:id>', methods=['GET', 'POST'])
def edit_timetable(id):
    if session.get('role') != 'admin': return redirect(url_for('index'))
    
    conn = db.get_db()
    if request.method == 'POST':
        try:
            conn.execute(
                "UPDATE Timetable SET day=?, start_time=?, end_time=?, subject=? WHERE id=?",
                (request.form['day'].lower(), request.form['start_time'], request.form['end_time'], request.form['subject'], id)
            )
            conn.commit()
            flash('Updated.', 'success')
            return redirect(url_for('timetable'))
        except Exception as e:
            flash(f'Error: {e}', 'error')
            
    entry = conn.execute("SELECT * FROM Timetable WHERE id=?", (id,)).fetchone()
    conn.close()
    
    if not entry:
        flash('Entry not found.', 'error')
        return redirect(url_for('timetable'))
        
    return render_template('edit_timetable.html', entry=entry)

# --- 8. Mark Attendance ---

@app.route('/mark_attendance')
def mark_attendance():
    if session.get('role') != 'admin': return redirect(url_for('index'))
    
    global attendance_marker
    if not attendance_marker:
        try:
            attendance_marker = model.AttendanceMarker()
        except Exception as e:
            flash(f"Model Error: {e}", 'error')
            return redirect(url_for('admin_dashboard'))
            
    return render_template('mark_attendance.html')

@app.route('/video_feed_mark')
def video_feed_mark():
    if session.get('role') != 'admin': return redirect(url_for('index'))
    return Response(attendance_marker.get_video_frames(), 
                    mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/camera_settings', methods=['GET', 'POST'])
def camera_settings():
    if session.get('role') != 'admin': return redirect(url_for('index'))
    
    if request.method == 'POST':
        source = request.form['source']
        try:
            with open("camera_config.txt", "w") as f:
                f.write(source)
            flash(f"Camera source updated.", 'success')
            
            global attendance_marker
            if attendance_marker:
                attendance_marker.release_camera()
            attendance_marker = model.AttendanceMarker()
            
        except Exception as e:
            flash(f"Error: {e}", 'error')
            
    current_source = model.get_camera_source()
    return render_template('camera_settings.html', current_source=current_source)

# --- 9. Reports & Export ---

@app.route('/reports')
def manage_reports():
    if session.get('role') != 'admin': return redirect(url_for('index'))
    
    conn = db.get_db()
    today = datetime.now()
    date_str = today.strftime('%Y-%m-%d')
    day_str = today.strftime('%A').lower()

    # Daily Summary Logic
    all_students = conn.execute('SELECT id, name FROM Student').fetchall()
    student_map = {s['id']: s['name'] for s in all_students}
    
    subjects_today = conn.execute('SELECT DISTINCT subject FROM Timetable WHERE day = ?', (day_str,)).fetchall()
    attendance_today = conn.execute('SELECT student_id, subject FROM Attendance WHERE date = ?', (date_str,)).fetchall()
    
    daily_summary = {}
    present_ids_today = set(a['student_id'] for a in attendance_today)

    for sub in subjects_today:
        subject_name = sub['subject']
        daily_summary[subject_name] = {'present': [], 'absent': []}
        
        present_in_sub = set(a['student_id'] for a in attendance_today if a['subject'] == subject_name)
        
        for s_id, s_name in student_map.items():
            if s_id in present_in_sub:
                daily_summary[subject_name]['present'].append(s_name)
            else:
                daily_summary[subject_name]['absent'].append(s_name)

    absent_all_day = [student_map[sid] for sid in student_map if sid not in present_ids_today]

    # Filterable Log Logic
    selected_range = request.args.get('range', 'today')
    query_params = []
    log_query = """
        SELECT s.name, s.enrollment, a.date, a.time, a.subject
        FROM Attendance a
        JOIN Student s ON s.id = a.student_id
    """
    
    if selected_range == 'today':
        log_query += " WHERE a.date = ?"
        query_params.append(date_str)
    elif selected_range == '7days':
        date_7 = (today - timedelta(days=7)).strftime('%Y-%m-%d')
        log_query += " WHERE a.date >= ?"
        query_params.append(date_7)
    elif selected_range == '30days':
        date_30 = (today - timedelta(days=30)).strftime('%Y-%m-%d')
        log_query += " WHERE a.date >= ?"
        query_params.append(date_30)
        
    log_query += " ORDER BY a.date DESC, a.time DESC"
    
    attendance_log = conn.execute(log_query, query_params).fetchall()
    conn.close()

    return render_template(
        'manage_reports.html', 
        today=date_str, 
        daily_summary=daily_summary, 
        absent_all_day_names=absent_all_day,
        attendance_log=attendance_log,
        selected_range=selected_range
    )

@app.route('/export_report')
def export_report():
    if session.get('role') != 'admin': return redirect(url_for('index'))
    
    conn = db.get_db()
    query = """
        SELECT s.name, s.enrollment, s.course, a.date, a.time, a.subject
        FROM Attendance a
        JOIN Student s ON s.id = a.student_id
        ORDER BY a.date, s.name, a.subject
    """
    df = pd.read_sql_query(query, conn)
    conn.close()
    
    if df.empty:
        flash("No attendance data to export.", 'error')
        return redirect(url_for('manage_reports'))
        
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, sheet_name='All_Attendance', index=False)
        try:
            summary = pd.crosstab(
                index=[df['enrollment'], df['name']], 
                columns=df['subject'], 
                margins=True, 
                margins_name="Total"
            )
            summary.to_excel(writer, sheet_name='Summary_by_Subject')
        except Exception:
            pass 
            
    output.seek(0)
    filename = f"Attendance_Report_{datetime.now().strftime('%Y%m%d')}.xlsx"
    
    return send_file(output, as_attachment=True, download_name=filename,
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

if __name__ == '__main__':
    app.run(debug=True, threaded=True)