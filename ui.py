from flask import Flask, render_template_string, request, redirect, url_for, flash
import requests
from cryptography.fernet import Fernet
import base64
import json
from cryptography.hazmat.primitives import serialization, hashes
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.backends import default_backend
import urllib3

# Disable SSL warnings for the UI to Auth Service connection
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

app = Flask(__name__)
app.secret_key = "securekey"

# ==============================================================================
# 1. CONNECT PAGE (No Changes)
# ==============================================================================
CONNECT_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Connect Car</title>
    <style>
        :root { --primary: #2563eb; --bg: #f3f4f6; --text: #1f2937; }
        body { font-family: system-ui, sans-serif; background: var(--bg); color: var(--text); display: flex; justify-content: center; height: 100vh; align-items: center; margin: 0; }
        .container { background: white; padding: 2rem; border-radius: 12px; box-shadow: 0 4px 6px rgba(0,0,0,0.1); width: 100%; max-width: 400px; }
        h2 { text-align: center; margin-top: 0; }
        input[type="text"], input[type="file"] { width: 100%; padding: 10px; margin: 10px 0; border: 1px solid #ddd; border-radius: 6px; box-sizing: border-box; }
        button { width: 100%; background: var(--primary); color: white; padding: 10px; border: none; border-radius: 6px; cursor: pointer; font-weight: bold; }
        button:hover { opacity: 0.9; }
        .alert { color: #ef4444; text-align: center; margin-top: 10px; font-size: 0.9rem; }
    </style>
</head>
<body>
    <div class="container">
        <h2>Step 1: Connect Car</h2>
        <form action="/connect" method="post" enctype="multipart/form-data">
            <label>Car ID</label>
            <input type="text" name="car_id" placeholder="e.g. CAR-101" required>
            <label>Security Certificate (Public)</label>
            <input type="file" name="cert" required>
            <button type="submit">Send Initial Auth Data</button>
        </form>
        {% with messages = get_flashed_messages() %}
            {% if messages %}<div class="alert">{{ messages[0] }}</div>{% endif %}
        {% endwith %}
    </div>
</body>
</html>
"""

# ==============================================================================
# 2. AUTH PAGE (Updated Modal for Checklist)
# ==============================================================================
AUTH_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Secure Authentication</title>
    <style>
        :root { --primary: #2563eb; --success: #10b981; --warn: #f59e0b; --bg: #f3f4f6; }
        body { font-family: monospace; background: var(--bg); color: #333; padding: 20px; display: flex; justify-content: center; }
        .container { background: white; padding: 2rem; border-radius: 12px; width: 100%; max-width: 600px; box-shadow: 0 10px 15px rgba(0,0,0,0.1); }
        
        h2 { margin-top: 0; border-bottom: 2px solid #eee; padding-bottom: 10px; }
        .section { margin-bottom: 20px; padding: 15px; border-radius: 8px; background: #f9fafb; border: 1px solid #e5e7eb; }
        .section h4 { margin: 0 0 10px 0; color: #6b7280; text-transform: uppercase; font-size: 0.8rem; }
        
        .code-box { background: #1f2937; color: #a5f3fc; padding: 10px; border-radius: 4px; word-break: break-all; font-size: 0.85rem; margin-bottom: 5px; }
        .label { font-weight: bold; font-size: 0.8rem; margin-bottom: 3px; display: block; }
        .encrypted { color: #f87171; }
        .decrypted { color: #34d399; }

        input[type="text"], input[type="file"], textarea { width: 100%; padding: 10px; margin: 5px 0 15px; border: 1px solid #ddd; border-radius: 6px; box-sizing: border-box; font-family: inherit; }
        textarea { min-height: 80px; }

        button { width: 100%; padding: 12px; border: none; border-radius: 6px; font-weight: bold; cursor: pointer; color: white; font-size: 1rem; margin-top: 10px; }
        .btn-decrypt { background: var(--warn); color: white; }
        .btn-encrypt { background: var(--primary); }
        .btn-send { background: var(--success); }

        /* Modal Styles */
        .modal { display: none; position: fixed; z-index: 10; left: 0; top: 0; width: 100%; height: 100%; background: rgba(0,0,0,0.5); backdrop-filter: blur(2px); }
        .modal-content { background: white; margin: 10% auto; padding: 25px; border-radius: 10px; width: 85%; max-width: 450px; text-align: center; box-shadow: 0 20px 25px -5px rgba(0, 0, 0, 0.1); }
        .btn-mechanic { background: #10b981; margin-top: 15px; }
        .btn-close { background: #6b7280; margin-top: 10px; }
        
        .upload-area { border: 2px dashed #cbd5e1; padding: 15px; text-align: center; background: #fff; margin-bottom: 10px; border-radius: 6px; }

        /* Checklist Styles */
        .checklist-box { text-align: left; background: #f0fdf4; padding: 15px; border-radius: 8px; margin: 15px 0; border: 1px solid #bbf7d0; }
        .checklist-item { margin-bottom: 8px; display: flex; align-items: center; font-size: 0.95rem; }
        .icon { margin-right: 10px; font-size: 1.1rem; }
    </style>
</head>
<body>

<div class="container">
    <h2>Secure Auth Protocol</h2>

    <div class="section">
        <h4>1. Received from Server</h4>
        <span class="label encrypted">🔒 Encrypted Session Key</span>
        <div class="code-box">{{ encrypted_key }}</div>
        
        <span class="label" style="color: #60a5fa; margin-top: 10px;">🔑 Auth Token</span>
        <div class="code-box" style="color: white;">{{ token }}</div>
    </div>

    {% if step == 1 %}
    <form action="/action/decrypt" method="post" enctype="multipart/form-data">
        <div class="upload-area">
            <label style="color:#ef4444; font-weight:bold;">⚠️ AUTH REQUIRED</label>
            <p style="font-size:0.8rem; margin:5px 0 10px;">Upload Car's Private Key to Decrypt Session</p>
            <input type="file" name="private_key_file" required>
        </div>
        
        <input type="hidden" name="encrypted_key" value="{{ encrypted_key }}">
        <input type="hidden" name="token" value="{{ token }}">
        <input type="hidden" name="car_id" value="{{ car_id }}">
        
        <button type="submit" class="btn-decrypt">🔓 Decrypt Session Key</button>
    </form>
    {% endif %}

    {% if step >= 2 %}
    <div class="section" style="border-left: 4px solid #34d399;">
        <h4>2. Decrypted Credentials</h4>
        <span class="label decrypted">✅ Decrypted Session Key</span>
        <div class="code-box" style="color: #34d399;">{{ decrypted_key }}</div>
    </div>

    <div class="section">
        <h4>3. Data Entry</h4>
        <form action="/action/encrypt" method="post">
            <label>Owner Name</label>
            <input type="text" name="owner_name" value="{{ owner_name or '' }}" {% if step == 3 %}readonly{% endif %} required>
            
            <label>Diagnostic JSON</label>
            <textarea name="diagnostic" placeholder='{"status": "OK", "battery": "98%", "engine_temp": 90}' {% if step == 3 %}readonly{% endif %} required>{{ diagnostic or '' }}</textarea>
            
            <input type="hidden" name="decrypted_key" value="{{ decrypted_key }}">
            <input type="hidden" name="token" value="{{ token }}">
            <input type="hidden" name="car_id" value="{{ car_id }}">
            <input type="hidden" name="encrypted_key_display" value="{{ encrypted_key }}">

            {% if step == 2 %}
            <button type="submit" class="btn-encrypt">🔐 Encrypt Data with Session Key</button>
            {% endif %}
        </form>
    </div>
    {% endif %}

    {% if step == 3 %}
    <div class="section" style="border-left: 4px solid #2563eb;">
        <h4>4. Ready for Transmission</h4>
        <span class="label encrypted">📦 Encrypted Payload</span>
        <div class="code-box">{{ encrypted_payload }}</div>
        
        <form action="/action/send" method="post">
            <input type="hidden" name="car_id" value="{{ car_id }}">
            <input type="hidden" name="token" value="{{ token }}">
            <input type="hidden" name="owner_name" value="{{ owner_name }}">
            <input type="hidden" name="encrypted_payload" value="{{ encrypted_payload }}">
            <input type="hidden" name="encrypted_key_original" value="{{ encrypted_key }}">
            
            <button type="submit" class="btn-send">🚀 Send Encrypted Data to Server</button>
        </form>
    </div>
    {% endif %}
</div>

{% with messages = get_flashed_messages(with_categories=true) %}
{% if messages %}
<div id="resultModal" class="modal" style="display: block;">
    <div class="modal-content">
        <h3 style="color: {% if messages[0][0] == 'Success' %}#10b981{% else %}#ef4444{% endif %}; margin-bottom: 5px;">{{ messages[0][0] }}</h3>
        
        {% if checklist %}
        <div class="checklist-box">
            <h4 style="margin: 0 0 10px 0; color: #166534; font-size: 0.9rem;">Federation Consensus:</h4>
            {% for item in checklist %}
            <div class="checklist-item">
                <span class="icon">✅</span>
                <span><strong>{{ item.node }}:</strong> {{ item.check }}</span>
            </div>
            {% endfor %}
        </div>
        {% else %}
        <p style="font-family: sans-serif; word-wrap: break-word;">{{ messages[0][1] }}</p>
        {% endif %}
        {% if messages[0][0] == 'Success' %}
        <button class="btn-mechanic" onclick="window.location.href = window.location.protocol + '//' + window.location.hostname + ':9001'">Open Mechanic Portal</button>
        {% endif %}
        <button class="btn-close" onclick="window.location.href='/'">Close / Restart</button>
    </div>
</div>
{% endif %}
{% endwith %}

</body>
</html>
"""

# ==============================================================================
# ROUTES
# ==============================================================================

@app.route("/", methods=["GET"])
def home():
    return redirect(url_for("connect_page"))

@app.route("/connect", methods=["GET"])
def connect_page():
    return render_template_string(CONNECT_TEMPLATE)

# STEP 1: Connect -> Get Encrypted Key
@app.route("/connect", methods=["POST"])
def connect_wifi():
    car_id = request.form.get("car_id")
    cert_file = request.files.get("cert")

    if not cert_file or not car_id:
        return "Missing fields", 400

    files = {'cert': (cert_file.filename, cert_file.stream, cert_file.content_type)}
    data = {'car_id': car_id}
    
    try:
        # Request to Server
        res = requests.post("https://localhost:5000/connect-wifi", files=files, data=data, timeout=5, verify=False)
        if res.status_code != 200: return f"Error: {res.text}"
        
        json_resp = res.json()
        
        return render_template_string(AUTH_TEMPLATE, 
            step=1,
            car_id=car_id,
            token=json_resp.get("token"),
            encrypted_key=json_resp.get("encrypted_session_key"))
    except Exception as e:
        return f"Connection Failed: {e}"

# STEP 2: UPLOAD PRIVATE KEY -> DECRYPT -> SHOW INPUT FORM
@app.route("/action/decrypt", methods=["POST"])
def decrypt_step():
    encrypted_key_b64 = request.form.get("encrypted_key")
    token = request.form.get("token")
    car_id = request.form.get("car_id")
    
    key_file = request.files.get("private_key_file")
    if not key_file:
        return "Error: No Private Key Uploaded!"

    try:
        key_data = key_file.read()
        encrypted_bytes = base64.b64decode(encrypted_key_b64)
        private_key = serialization.load_pem_private_key(key_data, password=None, backend=default_backend())

        decrypted_bytes = private_key.decrypt(
            encrypted_bytes,
            padding.OAEP(mgf=padding.MGF1(algorithm=hashes.SHA256()), algorithm=hashes.SHA256(), label=None)
        )
        
        return render_template_string(AUTH_TEMPLATE, 
            step=2,
            car_id=car_id,
            token=token,
            encrypted_key=encrypted_key_b64,
            decrypted_key=decrypted_bytes.hex())
    except Exception as e:
        return f"❌ Decryption Failed! Did you upload the correct key? Error: {e}"

# STEP 3: Encrypt Data -> Show Send Button
@app.route("/action/encrypt", methods=["POST"])
def encrypt_step():
    owner_name = request.form.get("owner_name")
    diagnostic = request.form.get("diagnostic")
    decrypted_key_hex = request.form.get("decrypted_key")
    token = request.form.get("token")
    car_id = request.form.get("car_id")
    encrypted_key_display = request.form.get("encrypted_key_display")

    try:
        session_key_bytes = bytes.fromhex(decrypted_key_hex)
        fernet_key = base64.urlsafe_b64encode(session_key_bytes[:32])
        f = Fernet(fernet_key)
        encrypted_payload = base64.b64encode(f.encrypt(diagnostic.encode())).decode()

        return render_template_string(AUTH_TEMPLATE, 
                                    step=3,
                                    car_id=car_id,
                                    token=token,
                                    owner_name=owner_name,
                                    diagnostic=diagnostic,
                                    encrypted_key=encrypted_key_display,
                                    decrypted_key=decrypted_key_hex,
                                    encrypted_payload=encrypted_payload)
    except Exception as e:
        return f"Encryption Error: {e}"

# STEP 4: Send to Server -> Show Checklist Modal
@app.route("/action/send", methods=["POST"])
def send_auth():
    payload = {
        "car_id": request.form.get("car_id"),
        "token": request.form.get("token"),
        "owner_name": request.form.get("owner_name"),
        "encrypted_data": request.form.get("encrypted_payload")
    }

    checklist = [] # Default empty list

    try:
        # Send data to Auth Service
        res = requests.post("https://localhost:8000/auth", json=payload, timeout=20, verify=False)
        
        if res.status_code == 200:
            flash("Authentication Successful! Data Verified.", "Success")
            
            # --- CREATE THE CHECKLIST ---
            # We hardcode these descriptions because we know what each Node ID corresponds to.
            # Node 1 = 8001 (Token Check)
            # Node 2 = 8002 (Abuse Check)
            # Node 3 = 8003 (Owner Check)
            checklist = [
                {"node": "Node 1 (8001)", "check": "Car Not in Abuse Table"},
                {"node": "Node 2 (8002)", "check": "Car_ID and Associated Token Valid"},
                {"node": "Node 3 (8003)", "check": "Car_ID and Owner's Name Verified"}
            ]
        else:
            flash(f"Server Rejected: {res.text}", "Failed")

    except Exception as e:
        flash(f"Network Error: {e}", "Error")

    return render_template_string(AUTH_TEMPLATE, 
                                step=3,
                                checklist=checklist, # Pass the checklist to the template
                                encrypted_key=request.form.get("encrypted_key_original"),
                                token=payload["token"],
                                encrypted_payload=payload["encrypted_data"],
                                owner_name=payload["owner_name"],
                                diagnostic=request.form.get("diagnostic") or "") # Keep form data
                                
if __name__ == "__main__":
    context = ('tls/server.crt', 'tls/server.key')
    app.run(host="0.0.0.0", port=9000, ssl_context=context, debug=True)