import json, logging, uuid, os, datetime
import azure.functions as func
from azure.cosmos import CosmosClient, exceptions

COSMOS_ENDPOINT = os.getenv("COSMOS_ENDPOINT")
COSMOS_KEY = os.getenv("COSMOS_KEY")
DATABASE_NAME = "incidentdb"
CONTAINER_NAME = "incidents"

def main(message: func.ServiceBusMessage):
    logging.error("=== Incident Processor Function Triggered ===")

    try:
        body = message.get_body().decode("utf-8")
        logging.info(f"Raw message: {body}")

        try:
            data = json.loads(body)
        except json.JSONDecodeError:
            logging.warning("Invalid JSON. Storing raw body.")
            data = {"description": body}

        essentials = data.get("data", {}).get("essentials", {})
        service = essentials.get("targetResourceName", "unknown-service")
        severity = essentials.get("severity", "Sev3")
        description = essentials.get("description", "No description")
        alert_rule = essentials.get("alertRule", "Generic Alert")

        incident = {
            "id": f"INC-{int(datetime.datetime.utcnow().timestamp())}",
            "created_at": datetime.datetime.utcnow().isoformat() + "Z",
            "service": service,
            "severity": severity,
            "status": "open",
            "description": description,
            "alert_rule": alert_rule,
            "region": "eastus",
            "correlation_id": f"corr-{uuid.uuid4().hex[:8]}"
        }

        if not COSMOS_ENDPOINT or not COSMOS_KEY:
            logging.error("Missing Cosmos DB credentials.")
            return

        client = CosmosClient(COSMOS_ENDPOINT, credential=COSMOS_KEY)
        db = client.get_database_client(DATABASE_NAME)
        container = db.get_container_client(CONTAINER_NAME)
        incident["id"] = f"INC-{int(datetime.datetime.utcnow().timestamp())}"
        container.upsert_item(incident)

        logging.info(f"Incident inserted: {incident['id']}")

    except Exception as e:
        import traceback
        logging.error("Function failed:")
        logging.error(traceback.format_exc())