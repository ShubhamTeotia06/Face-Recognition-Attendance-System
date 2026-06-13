#!/usr/bin/env python3
"""
Run script for Face Recognition Attendance System
"""
import sys
import subprocess

# First, ensure dependencies are installed
print("📦 Installing dependencies...")
subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", "requirements.txt", "-q"])
print("✅ Dependencies installed\n")

# Initialize database if needed
print("🗄️  Initializing database...")
import database
database.init_db()
print("✅ Database ready\n")

# Run the Flask app
print("🚀 Starting Flask application...")
print("📱 Open your browser and go to: http://localhost:5000")
print("👤 Default credentials:")
print("   Admin: admin / admin")
print("   Teacher: teacher / teacher")
print("\n" + "="*50 + "\n")

import app as flask_app
flask_app.app.run(debug=True, threaded=True, host='0.0.0.0', port=5000)