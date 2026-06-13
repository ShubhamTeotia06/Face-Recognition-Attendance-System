import sqlite3
import os

# Database file ka path
DB_PATH = 'instance/database.db'

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    # Folder check
    if not os.path.exists('instance'):
        os.makedirs('instance')

    conn = get_db()
    cursor = conn.cursor()
    
    # --- TABLES BANA RAHE HAIN ---

    # 1. User Table (Login ke liye)
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS User (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        role TEXT NOT NULL 
    );
    ''')
    
    # 2. Student Table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS Student (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER UNIQUE,
        name TEXT NOT NULL,
        enrollment TEXT UNIQUE NOT NULL,
        course TEXT,
        FOREIGN KEY (user_id) REFERENCES User (id)
    );
    ''')

    # 3. Teacher Table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS Teacher (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER UNIQUE,
        name TEXT NOT NULL,
        subject TEXT NOT NULL,
        FOREIGN KEY (user_id) REFERENCES User (id)
    );
    ''')
    
    # 4. Timetable Table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS Timetable (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        day TEXT NOT NULL,
        start_time TEXT NOT NULL,
        end_time TEXT NOT NULL,
        subject TEXT NOT NULL
    );
    ''')

    # 5. Attendance Table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS Attendance (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER NOT NULL,
        date TEXT NOT NULL,
        time TEXT NOT NULL,
        subject TEXT,
        FOREIGN KEY (student_id) REFERENCES Student (id)
    );
    ''')

    # --- DEFAULT USERS ADD KAR RAHE HAIN ---

    # Default Admin
    try:
        cursor.execute("INSERT INTO User (username, password, role) VALUES (?, ?, ?)", ('admin', 'admin', 'admin'))
        print("Admin user created: admin/admin")
    except:
        pass

    # Default Teacher (Demo ke liye)
    try:
        cursor.execute("INSERT INTO User (username, password, role) VALUES (?, ?, ?)", ('teacher', 'teacher', 'teacher'))
        # Teacher details link karna
        t_id = cursor.lastrowid
        cursor.execute("INSERT INTO Teacher (user_id, name, subject) VALUES (?, ?, ?)", (t_id, 'Demo Teacher', 'Maths'))
        print("Teacher user created: teacher/teacher")
    except:
        pass

    conn.commit()
    conn.close()
    print("Database ready")

if __name__ == "__main__":
    init_db()