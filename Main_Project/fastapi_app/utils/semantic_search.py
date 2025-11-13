# utils/semantic_search.py
import numpy as np
from sentence_transformers import SentenceTransformer
from azure.cosmos import CosmosClient
import os
from dotenv import load_dotenv

load_dotenv()

# Initialize embedding model
model = SentenceTransformer("all-MiniLM-L6-v2")

# Cosmos DB config
COSMOS_ENDPOINT = os.getenv("COSMOS_ENDPOINT")
COSMOS_KEY = os.getenv("COSMOS_KEY")
DATABASE_NAME = "incidentdb"
CONTAINER_NAME = "incidents"

client = CosmosClient(COSMOS_ENDPOINT, credential=COSMOS_KEY)
db = client.get_database_client(DATABASE_NAME)
container = db.get_container_client(CONTAINER_NAME)

def semantic_search_logs(query: str, top_k: int = 5):
    """Perform local semantic search across Cosmos DB logs using embeddings."""

    # Step 1: Encode query
    query_vector = model.encode(query)

    # Step 2: Get all logs from Cosmos
    items = list(container.read_all_items())
    if not items:
        return {"query": query, "results": []}

    # Step 3: Compute similarity between query and each log’s message
    similarities = []
    for doc in items:
        message = doc.get("message", "")
        if not message:
            continue
        msg_vec = model.encode(message)
        # cosine similarity
        sim = np.dot(query_vector, msg_vec) / (np.linalg.norm(query_vector) * np.linalg.norm(msg_vec))
        similarities.append((sim, doc))

    # Step 4: Sort by similarity
    similarities.sort(key=lambda x: x[0], reverse=True)
    top_matches = similarities[:top_k]

    # Step 5: Format response
    results = []
    for score, doc in top_matches:
        results.append({
            "id": doc.get("id"),
            "service": doc.get("service"),
            "message": doc.get("message"),
            "root_cause": doc.get("root_cause"),
            "remediation": doc.get("remediation"),
            "confidence": round(float(score), 3)
        })

    return {
        "query": query,
        "results": results
    }
    