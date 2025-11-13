# utils/servicebus_client.py
import os
import json
from azure.servicebus import ServiceBusClient, ServiceBusMessage
from dotenv import load_dotenv

load_dotenv()

SB_CONN_STR = os.getenv("SERVICEBUS_CONN_STR")
SB_QUEUE = os.getenv("SERVICEBUS_QUEUE", "incident-queue")


def send_to_servicebus(payload: dict):
    if not SB_CONN_STR:
        raise ValueError("SERVICEBUS_CONN_STR not found in environment.")
    msg = ServiceBusMessage(json.dumps(payload))
    with ServiceBusClient.from_connection_string(SB_CONN_STR) as client:
        sender = client.get_queue_sender(queue_name=SB_QUEUE)
        with sender:
            sender.send_messages(msg)