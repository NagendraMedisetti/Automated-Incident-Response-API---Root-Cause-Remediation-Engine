# app.py
import os
import json
import uuid
import datetime
from fastapi import FastAPI, HTTPException, Request, Query
from pydantic import BaseModel
from dotenv import load_dotenv

from utils.cosmos_client import get_cosmos_container
from utils.servicebus_client import send_to_servicebus
from utils.vector_search import find_remediation
from utils.semantic_search import semantic_search_logs


load_dotenv()

app = FastAPI(title="Intelligent Log Insights API", version="1.0")

# Cosmos setup
container = get_cosmos_container()

# ---------------- MODELS ---------------- #
class IncidentIn(BaseModel):
    service: str
    severity: str
    message: str


# ---------------- ROUTES ---------------- #
@app.post("/ingest")
async def ingest(incident: IncidentIn):
    """Accept a log, analyze it, generate remediation, store and queue it"""

    # Construct incident data
    incident_data = {
        "id": f"INC-{int(datetime.datetime.utcnow().timestamp())}-{uuid.uuid4().hex[:6]}",
        "timestamp": datetime.datetime.utcnow().isoformat() + "Z",
        "service": incident.service,
        "severity": incident.severity,
        "message": incident.message,
    }

    # Analyze with vector search
    remediation_result = find_remediation(incident.message)
    incident_data["root_cause"] = remediation_result["root_cause"]
    incident_data["remediation"] = remediation_result["remediation"]
    incident_data["confidence"] = remediation_result["confidence"]

    # Send to Service Bus
    try:
        send_to_servicebus(incident_data)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Service Bus Error: {e}")

    # Store in Cosmos DB
    try:
        container.upsert_item(incident_data)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Cosmos DB Error: {e}")

    # Response
    return {
        "status": "queued_and_stored",
        "incident_id": incident_data["id"],
        "service": incident_data["service"],
        "root_cause": remediation_result["root_cause"],
        "remediation": remediation_result["remediation"],
        "confidence": remediation_result["confidence"]
    }




from fastapi import Body

@app.post("/semantic-search")
def semantic_search_endpoint(query: str = Body(..., embed=True), k: int = 5):
    """
    Semantic search through stored logs using embeddings.
    Example: { "query": "Find database timeout issues" }
    """
    result = semantic_search_logs(query, top_k=k)
    return result




@app.get("/logs")
def get_logs(service: str | None = None, severity: str | None = None, limit: int = Query(10, le=100)):
    """Fetch recent logs"""
    query = "SELECT * FROM c"
    conditions, params = [], []
    if service:
        conditions.append("c.service=@service")
        params.append({"name": "@service", "value": service})
    if severity:
        conditions.append("c.severity=@severity")
        params.append({"name": "@severity", "value": severity})
    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    query += f" ORDER BY c.timestamp DESC OFFSET 0 LIMIT {limit}"

    items = list(container.query_items(query=query, parameters=params, enable_cross_partition_query=True))
    return {"count": len(items), "logs": items}




