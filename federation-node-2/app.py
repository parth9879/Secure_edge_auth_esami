from flask import Flask, request, jsonify
import psycopg2
import os
from cryptography.fernet import Fernet
from datetime import datetime

app = Flask(__name__)

# --- CONFIGURATION ---
# PASTE YOUR MASTER KEY HERE (Must match server.py exactly)
MASTER_KEY = b'L2cXcFqRiQX6_4GthszHcB5uBDUOJiUGSqjgyVl2Q9o=' 
cipher = Fernet(MASTER_KEY)

DB_URL = "postgresql://neondb_owner:npg_v9XF7jmtQbfZ@ep-steep-wave-a8ksvt79-pooler.eastus2.azure.neon.tech/neondb?sslmode=require&channel_binding=require"

@app.route("/vote", methods=["POST"])
def vote():
    data = request.get_json()
    car_id = data.get("car_id")
    incoming_token = data.get("token")
    
    print(f"[Node 1] 🔍 Checking: Car={car_id}")

    conn = None
    try:
        conn = psycopg2.connect(DB_URL)
        cur = conn.cursor()
        
        # 1. Fetch Token AND Expiry Time
        query = "SELECT token, session_expires_at FROM car_entry WHERE car_id = %s"
        cur.execute(query, (car_id,))
        result = cur.fetchone()
        
        cur.close()
        conn.close()

        if result:
            encrypted_db_token = result[0]
            expires_at = result[1] # This is a datetime object from Postgres
            
            # --- EXPIRY CHECK ---
            # We get the current time (Naive, assuming DB returns naive CET or we strip TZ)
            # Safe comparison: Convert DB time to naive if needed
            if expires_at.tzinfo:
                expires_at = expires_at.replace(tzinfo=None)
            
            # Since server.py stores CET, we compare against local system time 
            # (assuming your laptop/server is also roughly in that zone or UTC)
            # A robust fix is to fetch the current DB time: "SELECT NOW() AT TIME ZONE 'CET'"
            # But for simplicity, we check against Python's now:
            if datetime.now() > expires_at:
                print(f"[Node 1] ❌ EXPIRED. Token valid until {expires_at}, but now is {datetime.now()}")
                return jsonify({"vote": "REJECT", "reason": "Expired"})

            try:
                # 2. Decrypt the DB token
                decrypted_db_token = cipher.decrypt(encrypted_db_token.encode()).decode()
                
                # 3. Compare Tokens
                if decrypted_db_token == incoming_token:
                    print("[Node 1] ✅ Tokens Match & Time Valid! Voting APPROVE.")
                    return jsonify({"vote": "APPROVE"})
                else:
                    print(f"[Node 1] ❌ Token Mismatch.")
                    return jsonify({"vote": "REJECT"})
            
            except Exception as e:
                print(f"[Node 1] ⚠️ Decryption Failed: {e}")
                return jsonify({"vote": "REJECT"})
        else:
            print("[Node 1] ❌ Car ID not found.")
            return jsonify({"vote": "REJECT"})

    except Exception as e:
        print(f"[Node 1] ⚠️ DB Error: {e}")
        if conn: conn.close()
        return jsonify({"error": str(e), "vote": "REJECT"})

if __name__ == "__main__":
    print("🚀 Node 1 Running on HTTPS Port 8001")
    context = ('server.crt', 'server.key')
    app.run(host="0.0.0.0", port=8002, ssl_context=context)