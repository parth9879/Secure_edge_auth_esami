from flask import Flask, request, jsonify
import psycopg2

app = Flask(__name__)

# NEON DB CONFIGURATION
DB_URL = "postgresql://neondb_owner:npg_v9XF7jmtQbfZ@ep-steep-wave-a8ksvt79-pooler.eastus2.azure.neon.tech/neondb?sslmode=require&channel_binding=require"

@app.route("/vote", methods=["POST"])
def vote():
    data = request.get_json()
    car_id = data.get("car_id")
    owner_name = data.get("owner_name")
    
    print(f"[Node 3] 🔍 Verifying Owner: {owner_name} for Car: {car_id}")

    conn = None
    try:
        # FIX: Connect freshly for this request
        conn = psycopg2.connect(DB_URL)
        cur = conn.cursor()
        
        # Check car_table for match
        cur.execute("SELECT * FROM car_table WHERE car_id = %s AND owner_name = %s", (car_id, owner_name))
        result = cur.fetchone()
        
        cur.close()
        conn.close()

        if result:
            print(f"[Node 3] ✅ Owner Match Confirmed. Voting APPROVE.")
            return jsonify({"vote": "APPROVE"})
        else:
            print(f"[Node 3] ❌ Owner Mismatch or Car Unknown. Voting REJECT.")
            return jsonify({"vote": "REJECT1"})
            
    except Exception as e:
        print(f"[Node 3] ⚠️ DB Error: {e}")
        if conn: conn.close()
        return jsonify({"error": str(e), "vote": "REJECT2"})

if __name__ == "__main__":
    print("🚀 Node 3 Running on HTTPS Port 8003")
    context = ('server.crt', 'server.key')
    app.run(host="0.0.0.0", port=8003, ssl_context=context)