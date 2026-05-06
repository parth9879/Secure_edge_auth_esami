from flask import Flask, render_template_string, request, redirect, url_for, flash, session
import psycopg2
from psycopg2.extras import RealDictCursor
from werkzeug.security import check_password_hash

app = Flask(__name__)
app.secret_key = "mechanic_secure_key" 

# ==============================================================================
# ⚙️ NEON DATABASE CONFIGURATION
# ==============================================================================
DATABASE_URL = "postgresql://neondb_owner:npg_v9XF7jmtQbfZ@ep-steep-wave-a8ksvt79-pooler.eastus2.azure.neon.tech/neondb?sslmode=require&channel_binding=require"

# --------------------------------------------------------------------------
# TEMPLATE: LOGIN (Updated with Back Button)
# --------------------------------------------------------------------------
LOGIN_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Mechanic Login</title>
    <style>
        :root { --primary: #10b981; --bg: #f3f4f6; --text: #1f2937; }
        body { font-family: system-ui, sans-serif; background: var(--bg); display: flex; justify-content: center; align-items: center; height: 100vh; margin: 0; }
        .card { background: white; padding: 2rem; border-radius: 12px; box-shadow: 0 4px 6px rgba(0,0,0,0.1); width: 100%; max-width: 350px; }
        h2 { text-align: center; color: var(--text); margin-top: 0; }
        input { width: 100%; padding: 10px; margin: 10px 0; border: 1px solid #ddd; border-radius: 6px; box-sizing: border-box; }
        
        .btn-login { width: 100%; background: var(--primary); color: white; padding: 10px; border: none; border-radius: 6px; cursor: pointer; font-weight: bold; margin-bottom: 10px; }
        .btn-login:hover { opacity: 0.9; }
        
        .btn-back { 
            display: block; 
            width: 100%; 
            text-align: center; 
            background: #e5e7eb; 
            color: #374151; 
            padding: 10px; 
            border-radius: 6px; 
            text-decoration: none; 
            font-size: 0.9rem; 
            font-weight: 600; 
            box-sizing: border-box;
        }
        .btn-back:hover { background: #d1d5db; }

        .error { color: #ef4444; text-align: center; margin-top: 10px; font-size: 0.9rem; }
    </style>
</head>
<body>
    <div class="card">
        <h2>Mechanic Portal</h2>
        <form action="/login" method="post">
            <input type="text" name="username" placeholder="Username" required>
            <input type="password" name="password" placeholder="Password" required>
            <button type="submit" class="btn-login">Login</button>
        </form>
        
        <button onclick="window.location.href = window.location.protocol + '//' + window.location.hostname + ':9000'" class="btn-back" style="width:100%;">
        ← Back to Connect Car
        </button>   
        {% with messages = get_flashed_messages() %}
        {% if messages %}
            <div class="error">{{ messages[0] }}</div>
        {% endif %}
        {% endwith %}
    </div>
</body>
</html>
"""

# --------------------------------------------------------------------------
# TEMPLATE: DASHBOARD (The Tiles)
# --------------------------------------------------------------------------
DASHBOARD_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>Mechanic Dashboard</title>
    <style>
        :root { --primary: #10b981; --bg: #f3f4f6; --text: #1f2937; }
        body { font-family: system-ui, sans-serif; background: var(--bg); color: var(--text); padding: 2rem; }
        .container { max-width: 1200px; margin: 0 auto; }
        
        header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 2rem; }
        h1 { margin: 0; color: var(--primary); }
        .btn-logout { background: #ef4444; color: white; text-decoration: none; padding: 8px 16px; border-radius: 6px; font-size: 0.9rem; }

        .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 1.5rem; }
        
        .car-tile { 
            background: white; 
            padding: 1.5rem; 
            border-radius: 12px; 
            box-shadow: 0 4px 6px rgba(0,0,0,0.05); 
            transition: transform 0.2s, box-shadow 0.2s;
            border-left: 5px solid var(--primary);
        }
        .car-tile:hover { transform: translateY(-3px); box-shadow: 0 10px 15px rgba(0,0,0,0.1); }
        
        .tile-header { font-size: 1.1rem; font-weight: bold; margin-bottom: 0.5rem; display: flex; justify-content: space-between; }
        .timestamp { color: #6b7280; font-size: 0.85rem; margin-bottom: 1rem; }
        
        .status-badge { display: inline-block; padding: 4px 8px; border-radius: 4px; font-size: 0.8rem; font-weight: bold; }
        .status-ok { background: #d1fae5; color: #065f46; }
        .status-err { background: #fee2e2; color: #991b1b; }

        .btn-view { display: block; width: 100%; text-align: center; background: #e5e7eb; color: #374151; padding: 8px; border-radius: 6px; text-decoration: none; margin-top: 1rem; font-weight: 600; }
        .btn-view:hover { background: #d1d5db; }
    </style>
</head>
<body>
    <div class="container">
        <header>
            <div>
                <h1>Mechanic Dashboard</h1>
                <div style="color: #6b7280; margin-top: 5px;">Logged in as: <strong>{{ username }}</strong></div>
            </div>
            <a href="/logout" class="btn-logout">Logout</a>
        </header>

        <h3>Available Vehicles</h3>
        
        <div class="grid">
            {% for car in diagnostics %}
            <div class="car-tile">
                <div class="tile-header">
                    <span>{{ car.car_id }}</span>
                    {% if car.check_engine_light %}
                        <span class="status-badge status-err">⚠ Check Engine</span>
                    {% else %}
                        <span class="status-badge status-ok">OK</span>
                    {% endif %}
                </div>
                <div class="timestamp">Last Update: {{ car.data.strftime('%Y-%m-%d %H:%M') }}</div>
                <a href="/car/{{ car.car_id }}" class="btn-view">View Full Diagnostic Report</a>
            </div>
            {% else %}
            <p style="grid-column: 1/-1; text-align: center; color: #6b7280;">No vehicles connected yet.</p>
            {% endfor %}
        </div>
    </div>
</body>
</html>
"""

# --------------------------------------------------------------------------
# TEMPLATE: DETAIL VIEW (The Dynamic Page)
# --------------------------------------------------------------------------
DETAIL_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>Report: {{ car.car_id }}</title>
    <style>
        :root { --primary: #10b981; --bg: #f3f4f6; --text: #1f2937; }
        body { font-family: system-ui, sans-serif; background: var(--bg); color: var(--text); padding: 2rem; }
        .container { max-width: 900px; margin: 0 auto; }
        
        .header { background: white; padding: 2rem; border-radius: 12px; margin-bottom: 1.5rem; display: flex; justify-content: space-between; align-items: center; box-shadow: 0 4px 6px rgba(0,0,0,0.05); }
        h1 { margin: 0; font-size: 1.5rem; }
        .btn-back { background: #6b7280; color: white; text-decoration: none; padding: 8px 16px; border-radius: 6px; }

        .dashboard-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 1.5rem; }
        .panel { background: white; padding: 1.5rem; border-radius: 12px; box-shadow: 0 2px 4px rgba(0,0,0,0.05); }
        .panel h3 { margin-top: 0; color: #4b5563; border-bottom: 2px solid #f3f4f6; padding-bottom: 10px; }
        
        .stat-row { display: flex; justify-content: space-between; margin-bottom: 12px; font-size: 1.1rem; }
        .stat-label { color: #6b7280; }
        .stat-val { font-weight: bold; }
        
        .alert { color: #ef4444; font-weight: bold; }
        .ok { color: #10b981; font-weight: bold; }
        
        .tires-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; text-align: center; }
        .tire { background: #f9fafb; padding: 10px; border-radius: 8px; border: 1px solid #e5e7eb; }
        .tire-label { font-size: 0.8rem; color: #6b7280; display: block; margin-bottom: 4px; }
        .tire-val { font-size: 1.2rem; font-weight: bold; }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <div>
                <h1>Vehicle Diagnostic Report</h1>
                <div style="color: #6b7280; margin-top: 4px;">ID: {{ car.car_id }}</div>
            </div>
            <a href="/" class="btn-back">← Back to Dashboard</a>
        </div>

        <div class="dashboard-grid">
            <div class="panel">
                <h3>Engine & Fluids</h3>
                <div class="stat-row">
                    <span class="stat-label">Check Engine Light</span>
                    {% if car.check_engine_light %}
                        <span class="stat-val alert">ON</span>
                    {% else %}
                        <span class="stat-val ok">OFF</span>
                    {% endif %}
                </div>
                <div class="stat-row">
                    <span class="stat-label">Engine Temp</span>
                    <span class="stat-val">{{ car.engine_temp_celsius }}°C</span>
                </div>
                <div class="stat-row">
                    <span class="stat-label">Oil Pressure</span>
                    <span class="stat-val">{{ car.oil_pressure_psi }} PSI</span>
                </div>
                <div class="stat-row">
                    <span class="stat-label">Brake Fluid</span>
                    <span class="stat-val">{{ car.brake_fluid_level }}</span>
                </div>
            </div>

            <div class="panel">
                <h3>Electrical System</h3>
                <div class="stat-row">
                    <span class="stat-label">Battery Voltage</span>
                    <span class="stat-val">{{ car.battery_voltage }} V</span>
                </div>
                <div class="stat-row">
                    <span class="stat-label">Last Data Sync</span>
                    <span class="stat-val" style="font-size: 0.9rem;">{{ car.data.strftime('%Y-%m-%d %H:%M:%S') }}</span>
                </div>
            </div>

            <div class="panel" style="grid-column: 1 / -1;">
                <h3>Tire Pressure Monitoring (PSI)</h3>
                <div class="tires-grid">
                    <div class="tire">
                        <span class="tire-label">Front Left</span>
                        <span class="tire-val">{{ car.tire_pressure_front_left }}</span>
                    </div>
                    <div class="tire">
                        <span class="tire-label">Front Right</span>
                        <span class="tire-val">{{ car.tire_pressure_front_right }}</span>
                    </div>
                    <div class="tire">
                        <span class="tire-label">Rear Left</span>
                        <span class="tire-val">{{ car.tire_pressure_rear_left }}</span>
                    </div>
                    <div class="tire">
                        <span class="tire-label">Rear Right</span>
                        <span class="tire-val">{{ car.tire_pressure_rear_right }}</span>
                    </div>
                </div>
            </div>
        </div>
    </div>
</body>
</html>
"""

# --------------------------------------------------------------------------
# DB UTILS
# --------------------------------------------------------------------------
def get_db_connection():
    try:
        conn = psycopg2.connect(DATABASE_URL)
        return conn
    except Exception as e:
        print(f"DB Connection Error: {e}")
        return None

# --------------------------------------------------------------------------
# ROUTES
# --------------------------------------------------------------------------

@app.route("/", methods=["GET"])
def index():
    if 'user' not in session:
        return render_template_string(LOGIN_TEMPLATE)

    conn = get_db_connection()
    if not conn:
        return "Database Connection Error", 500

    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        # Fetch overview list
        cur.execute("SELECT car_id, check_engine_light, data FROM diagnostic_data ORDER BY data DESC")
        rows = cur.fetchall()
        cur.close()
        conn.close()
        return render_template_string(DASHBOARD_TEMPLATE, username=session['user'], diagnostics=rows)
    except Exception as e:
        return f"Error fetching data: {e}", 500

@app.route("/car/<car_id>", methods=["GET"])
def car_detail(car_id):
    if 'user' not in session:
        return redirect(url_for('index'))

    conn = get_db_connection()
    if not conn:
        return "Database Error", 500

    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        # Fetch SPECIFIC car data dynamically
        cur.execute("SELECT * FROM diagnostic_data WHERE car_id = %s", (car_id,))
        car_data = cur.fetchone()
        cur.close()
        conn.close()

        if not car_data:
            return "Car ID not found", 404

        return render_template_string(DETAIL_TEMPLATE, car=car_data)
        
    except Exception as e:
        return f"Error fetching detail: {e}", 500

@app.route("/login", methods=["POST"])
def login():
    username = request.form.get("username")
    password = request.form.get("password")
    
    conn = get_db_connection()
    if not conn:
        flash("Database connection failed.")
        return redirect(url_for("index"))

    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        
        # 1. Get the user (and their HASHED password) from DB
        # Note: We use %s to prevent SQL Injection here too!
        cur.execute("SELECT * FROM mechanics WHERE username = %s", (username,))
        user = cur.fetchone()
        
        cur.close()
        conn.close()
        
        # 2. Verify the Hash
        # check_password_hash(stored_hash, user_input) -> Returns True or False
        if user and check_password_hash(user['password'], password):
            session['user'] = user['username']
            return redirect(url_for("index"))
        else:
            flash("Invalid credentials.")
            return redirect(url_for("index"))
            
    except Exception as e:
        flash(f"Login error: {str(e)}")
        return redirect(url_for("index"))

@app.route("/logout")
def logout():
    session.pop('user', None)
    return redirect(url_for("index"))

if __name__ == "__main__":
    # Load the certificates (Make sure the 'tls' folder exists in the container)
    context = ('tls/server.crt', 'tls/server.key')
    app.run(host="0.0.0.0", port=9001, ssl_context=context, debug=True)