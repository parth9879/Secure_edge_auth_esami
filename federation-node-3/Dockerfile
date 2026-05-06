FROM python:3.11-slim

WORKDIR /app

# 1. Install dependencies
# CHANGE: Context is Root, so we must specify the folder path
COPY federation-node-3/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 2. Copy the app code
# CHANGE: Context is Root, so we point to the specific folder
COPY federation-node-3/app.py .
COPY federation-node-3/ca.crt .

# 3. Copy the TLS certificates
# This works correctly now because 'tls' is in the root
COPY tls/node3.crt ./server.crt
COPY tls/node3.key ./server.key

EXPOSE 8001

CMD ["python", "app.py"]