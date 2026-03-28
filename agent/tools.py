"""Tool implementations and Anthropic API tool definitions."""

import functools
import json
import logging
import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from backend.mock_db import MockDatabase

logger = logging.getLogger(__name__)

# Shared DB instance (singleton-like for the process)
_db = MockDatabase()


# ---------------------------------------------------------------------------
# Retry decorator
# ---------------------------------------------------------------------------

def retry(max_attempts: int = 3, delay: float = 0.5, backoff: float = 2.0):
    """Retry a function with exponential backoff on any exception."""
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            current_delay = delay
            for attempt in range(1, max_attempts + 1):
                try:
                    return func(*args, **kwargs)
                except Exception as exc:
                    if attempt == max_attempts:
                        raise
                    logger.warning(
                        "Attempt %d/%d for %s failed: %s. Retrying in %.1fs...",
                        attempt, max_attempts, func.__name__, exc, current_delay,
                    )
                    time.sleep(current_delay)
                    current_delay *= backoff
        return wrapper
    return decorator


# ---------------------------------------------------------------------------
# Tool functions
# ---------------------------------------------------------------------------

@retry()
def get_customer(customer_id: str) -> dict:
    """Retrieve customer account information."""
    customer = _db.get_customer(customer_id)
    if not customer:
        return {"error": f"Customer '{customer_id}' not found."}
    return {"success": True, "customer": customer}


@retry()
def lookup_order(order_id: str) -> dict:
    """Look up order details by order ID."""
    order = _db.get_order(order_id)
    if not order:
        return {"error": f"Order '{order_id}' not found."}
    return {"success": True, "order": order}


@retry()
def process_refund(order_id: str) -> dict:
    """Process a refund for a delivered order."""
    if _db.is_refund_processed(order_id):
        return {"error": f"A refund has already been processed for order '{order_id}'."}

    order = _db.get_order(order_id)
    if not order:
        return {"error": f"Order '{order_id}' not found."}

    if order["status"] == "delivered":
        refund = _db.process_refund(order_id)
        return {"success": True, "refund": refund}
    elif order["status"] == "cancelled":
        return {"error": "Order is already cancelled; a refund may have been issued previously."}
    else:
        return {
            "error": (
                f"Cannot process refund for an order with status '{order['status']}'. "
                "The order must be in 'delivered' status."
            )
        }


def escalate_to_human(reason: str) -> dict:
    """Escalate the issue to a human support agent."""
    ticket_id = _db.create_escalation_ticket(reason)
    return {
        "success": True,
        "ticket_id": ticket_id,
        "message": (
            f"Your issue has been escalated to our senior support team. "
            f"Ticket ID: {ticket_id}. "
            "A team member will contact you within 24 hours."
        ),
    }


# ---------------------------------------------------------------------------
# Anthropic API tool definitions
# ---------------------------------------------------------------------------

TOOL_DEFINITIONS = [
    {
        "name": "get_customer",
        "description": (
            "Retrieve customer account information including name, email, tier, and account status. "
            "Use this to verify a customer's identity or check their account details."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "customer_id": {
                    "type": "string",
                    "description": "The unique customer ID, e.g. 'CUST001'.",
                }
            },
            "required": ["customer_id"],
        },
    },
    {
        "name": "lookup_order",
        "description": (
            "Look up order details including items, total amount, status, and purchase date. "
            "Always call this before processing a refund."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "order_id": {
                    "type": "string",
                    "description": "The order ID to look up, e.g. 'ORD-1001'.",
                }
            },
            "required": ["order_id"],
        },
    },
    {
        "name": "process_refund",
        "description": (
            "Process a refund for a delivered order. "
            "Only call this after confirming via lookup_order that the order status is 'delivered'. "
            "This action is irreversible."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "order_id": {
                    "type": "string",
                    "description": "The order ID to refund.",
                }
            },
            "required": ["order_id"],
        },
    },
    {
        "name": "escalate_to_human",
        "description": (
            "Escalate the issue to a human support agent. Use when: "
            "(1) critical info is missing after 2 clarification attempts, "
            "(2) tool failures have occurred 3 or more times, "
            "(3) the issue involves legal threats, fraud, or high value (>$500), "
            "(4) the customer is extremely angry or threatening, "
            "(5) the issue cannot be resolved automatically."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "reason": {
                    "type": "string",
                    "description": (
                        "Detailed escalation reason: summarise the issue and what was attempted."
                    ),
                }
            },
            "required": ["reason"],
        },
    },
]

TOOL_FUNCTIONS = {
    "get_customer": get_customer,
    "lookup_order": lookup_order,
    "process_refund": process_refund,
    "escalate_to_human": escalate_to_human,
}
