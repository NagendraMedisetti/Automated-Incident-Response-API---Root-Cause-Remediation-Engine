# utils/cosmos_client.py
import os
from azure.cosmos import CosmosClient
from dotenv import load_dotenv

load_dotenv()

COSMOS_ENDPOINT = os.getenv("COSMOS_ENDPOINT")
COSMOS_KEY = os.getenv("COSMOS_KEY")
DATABASE_NAME = os.getenv("COSMOS_DB", "incidentdb")
CONTAINER_NAME = os.getenv("COSMOS_CONTAINER", "incidents")


def get_cosmos_container():
    if not COSMOS_ENDPOINT or not COSMOS_KEY:
        raise ValueError("Missing Cosmos DB credentials in environment.")
    client = CosmosClient(COSMOS_ENDPOINT, credential=COSMOS_KEY)
    db = client.get_database_client(DATABASE_NAME)
    container = db.get_container_client(CONTAINER_NAME)
    return container
