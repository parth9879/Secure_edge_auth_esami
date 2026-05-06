from flask import Flask, request, jsonify
import psycopg2

app = Flask(__name__)

# NEON DB CONFIGURATION
DB_URL = "postgresql://neondb_owner:npg_v9XF7jmtQbfZ@ep-steep-wave-a8ksvt79-pooler.eastus2.azure.neon.tech/neondb?sslmode=require&channel_binding=require"

@app.route("/vote", methods=["POST"])
def vote():
    data = request.get_json()
    car_id = data.get("car_id")
    print(f"[Node 2] 🔍 Checking Abuse List for: {car_id}")
    
    conn = None
    try:
        # FIX: Connect freshly for this request
        conn = psycopg2.connect(DB_URL)
        cur = conn.cursor()
        
        # Check abuse table
        cur.execute("SELECT * FROM abuse WHERE car_id = %s", (car_id,))
        result = cur.fetchone()
        
        cur.close()
        conn.close()

        if result:
            print(f"[Node 2] 🚨 ALERT: Car {car_id} is in ABUSE table! Voting REJECT.")
            return jsonify({"vote": "REJECT"})
        else:
            print(f"[Node 2] ✅ Car {car_id} is clean. Voting APPROVE.")
            return jsonify({"vote": "APPROVE"})

    except Exception as e:
        print(f"[Node 2] ⚠️ DB Error: {e}")
        if conn: conn.close()
        return jsonify({"error": str(e), "vote": "REJECT"})

if __name__ == "__main__":
    print("🚀 Node 2 Running on HTTPS Port 8002")
    context = ('server.crt', 'server.key')
    app.run(host="0.0.0.0", port=8001, ssl_context=context)