FROM python:3.11-slim

WORKDIR /app

# 1. Install dependencies
# CHANGE: Context is Root, so we must specify the folder path
COPY federation-node-2/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 2. Copy the app code
# CHANGE: Context is Root, so we point to the specific folder
COPY federation-node-2/app.py .
COPY federation-node-2/ca.crt .

# 3. Copy the TLS certificates
# This works correctly now because 'tls' is in the root
COPY tls/node2.crt ./server.crt
COPY tls/node2.key ./server.key

EXPOSE 8002

CMD ["python", "app.py"]