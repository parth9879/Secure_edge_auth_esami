FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Install OpenSSL and copy files
RUN apt-get update && apt-get install -y libssl-dev openssl

# Copy app files
COPY . /app
COPY certs/ca.crt .

# Install dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Expose HTTPS port
EXPOSE 443

# Command to run the app
CMD ["python", "app.py"]
