import json
import random
import datetime
import os
import time
import hmac
import hashlib
import base64
import requests
from dotenv import load_dotenv
from azure.storage.blob import BlobServiceClient

# Load environment variables from .env file
load_dotenv()

# --------------------------------------------------------------------
# ---- CONFIG ----
LOG_FILE = "app_logs.jsonl"
TOTAL_LOGS = int(input("Enter total number of logs to generate: "))
SLEEP_BETWEEN = 0.01
CONTAINER_NAME = "raw-logs"
BLOB_NAME = "app_logs.jsonl"

# ---- LOG ANALYTICS INFO ----
WORKSPACE_ID = os.getenv("LOG_ANALYTICS_WORKSPACE_ID")
SHARED_KEY = os.getenv("LOG_ANALYTICS_SHARED_KEY")
LOG_TYPE = "AppSyntheticLogs"  # Will appear as AppSyntheticLogs_CL table

# --------------------------------------------------------------------
# ---- SERVICES ----
SERVICES = [
    {"name": "payments-api", "patterns": ["timeout", "deadlock"], "code": 500, "root": "db_overload"},
    {"name": "auth-service", "patterns": ["token validation failed", "expired"], "code": 401, "root": "invalid_token"},
    {"name": "orders-api", "patterns": ["not found", "missing record"], "code": 404, "root": "no_data_found"},
    {"name": "inventory-api", "patterns": ["queue backlog", "delayed consumer"], "code": 503, "root": "downstream_backpressure"},
    {"name": "frontend-app", "patterns": ["cache miss", "redis eviction"], "code": 200, "root": "cache_thrash"},
]


# ---- LOG GENERATION ----
def generate_log():
    svc = random.choice(SERVICES)
    msg = random.choice(svc["patterns"])
    now = datetime.datetime.utcnow().isoformat() + "Z"
    return {
        "timestamp": now,
        "service": svc["name"],
        "instance": f"{svc['name']}-v1-{random.randint(1,5)}",
        "level": random.choice(["info", "warning", "error"]),
        "status_code": svc["code"],
        "message": f"{msg} (trace-{random.randint(1000,9999)})",
        "correlation_id": f"corr-{random.randint(10000,99999)}",
        "latency_ms": random.randint(50, 2000),
        "region": "eastus",
        "tags": {"env": "prod", "release": "v1.5.2", "root_cause": svc["root"]}
    }

def write_logs_to_file():
    with open(LOG_FILE, "w") as f:
        for i in range(1, TOTAL_LOGS + 1):
            f.write(json.dumps(generate_log()) + "\n")
            if i % 100 == 0:
                print(f"{i} logs written so far...")
            time.sleep(SLEEP_BETWEEN)
    print(f"Finished writing {TOTAL_LOGS} logs to {LOG_FILE}")

# --------------------------------------------------------------------
# ---- UPLOAD TO AZURE BLOB ----
def upload_to_blob():
    conn_str = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
    if not conn_str:
        raise ValueError("AZURE_STORAGE_CONNECTION_STRING not set")

    blob_service_client = BlobServiceClient.from_connection_string(conn_str)
    container_client = blob_service_client.get_container_client(CONTAINER_NAME)

    try:
        container_client.create_container()
    except Exception:
        pass  # container already exists

    blob_client = container_client.get_blob_client(BLOB_NAME)
    with open(LOG_FILE, "rb") as data:
        blob_client.upload_blob(data, overwrite=True)
    print(f"Uploaded {LOG_FILE} to container '{CONTAINER_NAME}' as blob '{BLOB_NAME}'")

# --------------------------------------------------------------------
# ---- LOG ANALYTICS UPLOAD (NO DCR METHOD) ----
def build_signature(workspace_id, shared_key, date, content_length, method, content_type, resource):
    x_headers = 'x-ms-date:' + date
    string_to_hash = f'{method}\n{content_length}\n{content_type}\n{x_headers}\n{resource}'
    bytes_to_hash = bytes(string_to_hash, encoding="utf-8")
    decoded_key = base64.b64decode(shared_key)
    encoded_hash = base64.b64encode(
        hmac.new(decoded_key, bytes_to_hash, hashlib.sha256).digest()
    ).decode()
    return f"SharedKey {workspace_id}:{encoded_hash}"

def send_to_log_analytics(records):
    """Send logs to Log Analytics using the Data Collector API."""
    if not WORKSPACE_ID or not SHARED_KEY:
        raise ValueError("LOG_ANALYTICS_WORKSPACE_ID or SHARED_KEY not set in environment variables")

    body = json.dumps(records)
    method = 'POST'
    content_type = 'application/json'
    resource = '/api/logs'
    rfc1123date = datetime.datetime.utcnow().strftime('%a, %d %b %Y %H:%M:%S GMT')
    content_length = len(body)
    signature = build_signature(WORKSPACE_ID, SHARED_KEY, rfc1123date, content_length, method, content_type, resource)
    uri = f'https://{WORKSPACE_ID}.ods.opinsights.azure.com{resource}?api-version=2016-04-01'

    headers = {
        'content-type': content_type,
        'Authorization': signature,
        'Log-Type': LOG_TYPE,
        'x-ms-date': rfc1123date
    }

    print("Sending logs to Log Analytics...")
    response = requests.post(uri, data=body, headers=headers)
    if response.status_code >= 300:
        print(f"Upload failed: {response.status_code} - {response.text}")
    else:
        print(f"Successfully uploaded {len(records)} records to Log Analytics ({LOG_TYPE}_CL).")

# --------------------------------------------------------------------
# ---- MAIN FLOW ----
if __name__ == "__main__":
    write_logs_to_file()
    upload_to_blob()

    # Read back the same file to send to Log Analytics
    with open(LOG_FILE, "r") as f:
        lines = [json.loads(line) for line in f if line.strip()]

    send_to_log_analytics(lines)