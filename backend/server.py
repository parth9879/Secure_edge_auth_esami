from flask import Flask, request, jsonify
from OpenSSL import crypto
from base64 import b64encode
import uuid
import psycopg2
import os
import subprocess
import sys
import json
from cryptography.hazmat.primitives import serialization, hashes
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.backends import default_backend
from cryptography.fernet import Fernet
from werkzeug.security import generate_password_hash
from datetime import datetime, timedelta


app = Flask(__name__)
MASTER_KEY = b'L2cXcFqRiQX6_4GthszHcB5uBDUOJiUGSqjgyVl2Q9o=' 
cipher = Fernet(MASTER_KEY)
def encrypt_db_data(data: str) -> str:
    """Encrypts a string so it is safe to store in the DB."""
    return cipher.encrypt(data.encode()).decode()

DB_URL = "postgresql://neondb_owner:npg_v9XF7jmtQbfZ@ep-steep-wave-a8ksvt79-pooler.eastus2.azure.neon.tech/neondb?sslmode=require&channel_binding=require"
def get_conn():
    return psycopg2.connect(DB_URL)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CAR_CERTS_DIR = os.path.join(BASE_DIR, "..", "certs")  # Where car certs are stored

# Generates a random 256-bit session key (hex encoded)
def generate_session_key():
    return os.urandom(32)  # 256-bit key

# Encrypt session key using car's public key
def encrypt_session_key(session_key: bytes, car_cert_path: str) -> str:
    try:
        with open(car_cert_path, 'rb') as f:
            car_cert = crypto.load_certificate(crypto.FILETYPE_PEM, f.read())
            pub_key_pem = crypto.dump_publickey(crypto.FILETYPE_PEM, car_cert.get_pubkey())

        pub_key = serialization.load_pem_public_key(pub_key_pem, backend=default_backend())

        encrypted = pub_key.encrypt(
            session_key,
            padding.OAEP(
                mgf=padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None
            )
        )
        return b64encode(encrypted).decode()
    except Exception as e:
        print(f"[x] Encryption error: {e}")
        return None

@app.route("/connect-wifi", methods=["POST"])
def connect_wifi():
    cert = request.files.get("cert")
    car_id = request.form.get("car_id")

    if not cert or not car_id:
        return jsonify({"error": "Missing fields"}), 400

    cert_data = cert.read()
    
    # 1. First, validate the certificate
    if not cert_is_valid(cert_data):
        return jsonify({"error": "Invalid Certificate"}), 403

    # Save the cert immediately (we need it for encryption in both cases)
    cert_path = os.path.join(CAR_CERTS_DIR, f"{car_id}.crt")
    with open(cert_path, 'wb') as f:
        f.write(cert_data)

    conn = get_conn()
    cur = conn.cursor()

    # --- STEP 1: CHECK FOR EXISTING SESSION ---
    try:
        cur.execute(
            "SELECT token, session_key, session_expires_at FROM car_entry WHERE car_id = %s", 
            (car_id,)
        )
        existing_session = cur.fetchone()

        if existing_session:
            encrypted_token_db = existing_session[0]
            encrypted_session_key_db = existing_session[1]
            expires_at = existing_session[2]

            # Remove timezone info for comparison
            if expires_at.tzinfo:
                expires_at = expires_at.replace(tzinfo=None)

            # CHECK: Is it still valid?
            if datetime.now() < expires_at:
                print(f"♻️  Re-using valid session for {car_id}")
                
                # A. Decrypt the internal DB values using Master Key
                original_token = cipher.decrypt(encrypted_token_db.encode()).decode()
                original_session_key_hex = cipher.decrypt(encrypted_session_key_db.encode()).decode()
                original_session_key_bytes = bytes.fromhex(original_session_key_hex)

                # B. Re-encrypt the Session Key for the Car (using the cert we just saved)
                # We must do this because the car can't read the DB format
                encrypted_key_for_car = encrypt_session_key(original_session_key_bytes, cert_path)

                cur.close()
                conn.close()

                return jsonify({
                    "token": original_token,
                    "encrypted_session_key": encrypted_key_for_car,
                    "status": "restored"
                }), 200
            else:
                print(f"⚠️  Session found for {car_id} but EXPIRED. Generating new one.")
    except Exception as e:
        print(f"Error checking session: {e}")

    # --- STEP 2: GENERATE NEW SESSION (If no valid one exists) ---
    print(f"🆕 Generating NEW session for {car_id}")
    token = str(uuid.uuid4())
    session_key = generate_session_key()

    # Encrypt for the CAR
    encrypted_session_key = encrypt_session_key(session_key, cert_path)

    if not encrypted_session_key:
        return jsonify({"error": "Failed to encrypt session key"}), 500
    
    # Encrypt for the DATABASE
    encrypted_token_db = encrypt_db_data(token)
    encrypted_session_key_db = encrypt_db_data(session_key.hex())

    # Insert/Update DB
    cur.execute(
        """INSERT INTO car_entry (car_id, token, session_key, timestamp, session_expires_at) 
            VALUES (%s, %s, %s, NOW() AT TIME ZONE 'CET', (NOW() AT TIME ZONE 'CET') + INTERVAL '15 minutes') 
            ON CONFLICT (car_id) DO UPDATE SET 
                token = EXCLUDED.token, 
                session_key = EXCLUDED.session_key, 
                timestamp = NOW() AT TIME ZONE 'CET',
                session_expires_at = (NOW() AT TIME ZONE 'CET') + INTERVAL '15 minutes'""",
        (car_id, encrypted_token_db, encrypted_session_key_db) 
    )
    conn.commit()
    cur.close()
    conn.close()
        
    return jsonify({
        "token": token, 
        "encrypted_session_key": encrypted_session_key,
        "status": "new"
    }), 200

# Dummy cert validation
def cert_is_valid(cert_data):
    """
    Cryptographically verifies that the uploaded certificate:
    1. Is a valid X.509 certificate.
    2. Has not expired.
    3. Was SIGNED by our internal CA (ca.crt).
    """
    print("🔒 Validating Certificate...")
    try:
        # 1. Load our Trust Anchor (CA Certificate)
        # We look for ca.crt in the ../certs folder relative to this script
        ca_cert_path = os.path.join(BASE_DIR, "..", "certs", "ca.crt")
        
        if not os.path.exists(ca_cert_path):
            print(f"❌ Server Error: CA Certificate not found at {ca_cert_path}")
            return False

        with open(ca_cert_path, 'rb') as f:
            ca_cert_data = f.read()
        
        # Load the CA and Client certs into OpenSSL objects
        ca_cert = crypto.load_certificate(crypto.FILETYPE_PEM, ca_cert_data)
        client_cert = crypto.load_certificate(crypto.FILETYPE_PEM, cert_data)

        # 2. Check Expiration (Start and End dates)
        if client_cert.has_expired():
            print(f"❌ Validation Failed: Certificate for {client_cert.get_subject().CN} has expired.")
            return False

        # 3. Verify Signature (The Mathematical Check)
        # We create a 'Store' containing our trusted CA, then try to verify the client cert against it.
        store = crypto.X509Store()
        store.add_cert(ca_cert)
        
        store_ctx = crypto.X509StoreContext(store, client_cert)
        
        # If this line succeeds, the signature is valid.
        # If it fails, it raises an exception.
        store_ctx.verify_certificate()
        
        print(f"✅ Certificate Verified for: {client_cert.get_subject().CN}")
        return True

    except crypto.X509StoreContextError as e:
        print(f"❌ Signature Verification Failed: {e}")
        return False
    except Exception as e:
        print(f"❌ General Validation Error: {e}")
        return False

def init_mechanic_db():
    print("--- Initializing Mechanic Database ---")
    try:
        conn = get_conn()
        cur = conn.cursor()
        
        # 1. Create the mechanics table
        cur.execute("""
            CREATE TABLE IF NOT EXISTS mechanics (
                id SERIAL PRIMARY KEY,
                username VARCHAR(50) UNIQUE NOT NULL,
                password VARCHAR(255) NOT NULL
            );
        """)
        
        # 2. HASH THE PASSWORD
        # We generate a secure hash for 'mechanic123'
        secure_password_hash = generate_password_hash('mechanic123')
        
        # 3. Insert the HASH, not the plain text
        cur.execute("""
            INSERT INTO mechanics (username, password) 
            VALUES ('admin', %s)
            ON CONFLICT (username) 
            DO UPDATE SET password = EXCLUDED.password;
        """, (secure_password_hash,))
        
        conn.commit()
        cur.close()
        conn.close()
        print("✅ SUCCESS: Mechanic DB initialized. Admin user secured with Hashing.")
        
    except Exception as e:
        print(f"❌ ERROR Initializing DB: {e}")

if __name__ == "__main__":
    # 1. INITIALIZE THE DATABASE (This was missing!)
    init_mechanic_db()
    base_dir = os.path.abspath(os.path.join(BASE_DIR, ".."))
    python_exe = sys.executable  # Use the same interpreter as this process

    auth_cmd = [python_exe, os.path.join(base_dir, "auth-service", "app.py")]
    ui_cmd = [python_exe, os.path.join(base_dir, "ui.py")]
    mechanic_cmd = [python_exe, os.path.join(base_dir, "mechanic.py")]

    subprocess.Popen(auth_cmd)
    subprocess.Popen(ui_cmd)
    subprocess.Popen(mechanic_cmd)

    context = ('tls/server.crt', 'tls/server.key')
    app.run(host="0.0.0.0", port=5000, ssl_context=context)
tim