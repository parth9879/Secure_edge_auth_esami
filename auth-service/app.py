from flask import Flask, request, jsonify
import requests
import os
import psycopg2
from cryptography.fernet import Fernet
import base64
import json
import urllib3
from datetime import datetime

# Disable insecure warnings since we are using verify=False
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

app = Flask(__name__)

# MUST MATCH THE KEY IN SERVER.PY
MASTER_KEY = b'L2cXcFqRiQX6_4GthszHcB5uBDUOJiUGSqjgyVl2Q9o=' 
cipher = Fernet(MASTER_KEY)

FED_NODES = [
    "https://federation-node-1:8001/vote",
    "https://federation-node-2:8002/vote",
    "https://federation-node-3:8003/vote"
]

DB_URL = "postgresql://neondb_owner:npg_v9XF7jmtQbfZ@ep-steep-wave-a8ksvt79-pooler.eastus2.azure.neon.tech/neondb?sslmode=require&channel_binding=require"
conn = psycopg2.connect(DB_URL)

@app.route("/auth", methods=["POST"])
def federated_auth():
    payload = request.get_json()
    votes = 0
    node_votes = {}

    for url in FED_NODES:
        try:
            # We use verify=False to avoid hostname mismatch errors in development
            res = requests.post(url, json=payload, timeout=3.0, verify=False)
            res_data = res.json()
            vote = res_data.get("vote")

            node_id = url.split("//")[1].split(":")[0]
            node_votes[node_id] = vote

            if vote == "APPROVE":
                votes += 1
            if "8001" in url and vote == "REJECT":
                break
        except Exception as e:
            node_votes[url] = f"ERROR: {str(e)}"

    if votes == 3:
        car_id = payload.get("car_id")
        encrypted_data = payload.get("encrypted_data")
        expires_at = None 
        encrypted_db_key = None
        try:
            cur = conn.cursor()
            cur.execute("SELECT session_key, session_expires_at FROM car_entry WHERE car_id = %s", (car_id,))
            result = cur.fetchone()
            
            if not result:
                return jsonify({"error": "Session key not found", "node_votes": node_votes}), 403
            
            encrypted_db_key = result[0]
            expires_at = result[1]

            if expires_at.tzinfo:
                expires_at = expires_at.replace(tzinfo=None)
            else:
                # Fallback if DB returns NULL for some reason
                return jsonify({"error": "Invalid Expiry Data", "node_votes": node_votes}), 500
            
            if datetime.now() > expires_at:
                print(f"❌ Session Expired for {car_id}")
                return jsonify({"error": "Session Expired. Re-connect required.", "node_votes": node_votes}), 403
            
            # --- DECRYPTION STEP ---
            try:
                # Decrypt the key from DB format back to Hex string
                session_key_hex = cipher.decrypt(encrypted_db_key.encode()).decode()
            except Exception as e:
                print(f"Decryption failed: {e}")
                return jsonify({"error": "Server Key Error"}), 500

            # Convert Hex string to bytes
            session_key = bytes.fromhex(session_key_hex)
            
            # Create Fernet instance for payload decryption
            fernet_key = base64.urlsafe_b64encode(session_key[:32])
            f = Fernet(fernet_key)

            decrypted_data = f.decrypt(base64.b64decode(encrypted_data)).decode()
            diag = json.loads(decrypted_data)

            # Insert decrypted data into DB
            cur.execute("""
                INSERT INTO diagnostic_data (
                    car_id, engine_temp_celsius, oil_pressure_psi, battery_voltage,
                    brake_fluid_level, tire_pressure_front_left, tire_pressure_front_right,
                    tire_pressure_rear_left, tire_pressure_rear_right, check_engine_light,
                    data
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW() AT TIME ZONE 'CET')
                ON CONFLICT (car_id) DO UPDATE SET
                    engine_temp_celsius = EXCLUDED.engine_temp_celsius,
                    oil_pressure_psi = EXCLUDED.oil_pressure_psi,
                    battery_voltage = EXCLUDED.battery_voltage,
                    brake_fluid_level = EXCLUDED.brake_fluid_level,
                    tire_pressure_front_left = EXCLUDED.tire_pressure_front_left,
                    tire_pressure_front_right = EXCLUDED.tire_pressure_front_right,
                    tire_pressure_rear_left = EXCLUDED.tire_pressure_rear_left,
                    tire_pressure_rear_right = EXCLUDED.tire_pressure_rear_right,
                    check_engine_light = EXCLUDED.check_engine_light,
                    data = NOW() AT TIME ZONE 'CET'
            """,
            (
                car_id, diag.get("engine_temp_celsius"), diag.get("oil_pressure_psi"),
                diag.get("battery_voltage"), diag.get("brake_fluid_level"),
                diag.get("tire_pressure_front_left"), diag.get("tire_pressure_front_right"),
                diag.get("tire_pressure_rear_left"), diag.get("tire_pressure_rear_right"),
                diag.get("check_engine_light")
            ))
            conn.commit()

            return jsonify({
                "jwt": "example.jwt.token",
                "unlock_key": "unlock123",
                "node_votes": node_votes,
                "stored_data": diag
            })

        except Exception as e:
            conn.rollback()
            return jsonify({"error": str(e), "node_votes": node_votes}), 500

    return jsonify({"error": "Rejected", "node_votes": node_votes}), 403

if __name__ == "__main__":
    context = ('tls/server.crt', 'tls/server.key')
    app.run(host="0.0.0.0", port=8000, ssl_context=context)