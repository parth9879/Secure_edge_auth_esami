FROM python:3.11-slim

WORKDIR /app

# 1. Install dependencies
# CHANGE: Context is Root, so we must specify the folder path
COPY federation-node-1/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 2. Copy the app code
# CHANGE: Context is Root, so we point to the specific folder
COPY federation-node-1/app.py .
COPY federation-node-1/ca.crt .

# CHANGE: Copy ONLY Node 1's specific certs
# We rename them to 'server.crt' and 'server.key' inside the container
# so we don't have to change the Python code!
COPY tls/node1.crt ./server.crt
COPY tls/node1.key ./server.key

EXPOSE 8001

CMD ["python", "app.py"]