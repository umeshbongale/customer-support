"""Mock database simulating a real customer support backend."""

import random
import string
from datetime import datetime


class MockDatabase:
    def __init__(self):
        self.customers = {
            "CUST001": {
                "customer_id": "CUST001",
                "name": "Alice Johnson",
                "email": "alice@example.com",
                "tier": "premium",
                "status": "active",
                "joined": "2022-03-15",
                "phone": "+1-555-0101",
            },
            "CUST002": {
                "customer_id": "CUST002",
                "name": "Bob Smith",
                "email": "bob@example.com",
                "tier": "standard",
                "status": "active",
                "joined": "2023-01-20",
                "phone": "+1-555-0102",
            },
            "CUST003": {
                "customer_id": "CUST003",
                "name": "Carol White",
                "email": "carol@example.com",
                "tier": "standard",
                "status": "suspended",
                "joined": "2021-11-05",
                "phone": "+1-555-0103",
            },
        }

        self.orders = {
            "ORD-1001": {
                "order_id": "ORD-1001",
                "customer_id": "CUST001",
                "items": [{"name": "Wireless Headphones", "qty": 1, "price": 89.99}],
                "total": 89.99,
                "status": "delivered",
                "date": "2024-01-10",
                "payment_method": "credit_card",
            },
            "ORD-1002": {
                "order_id": "ORD-1002",
                "customer_id": "CUST001",
                "items": [{"name": "Phone Case", "qty": 2, "price": 14.99}],
                "total": 29.98,
                "status": "shipped",
                "date": "2024-01-18",
                "payment_method": "credit_card",
            },
            "ORD-1003": {
                "order_id": "ORD-1003",
                "customer_id": "CUST002",
                "items": [{"name": "USB-C Cable", "qty": 3, "price": 9.99}],
                "total": 29.97,
                "status": "delivered",
                "date": "2024-01-05",
                "payment_method": "paypal",
            },
            "ORD-1004": {
                "order_id": "ORD-1004",
                "customer_id": "CUST002",
                "items": [{"name": "Laptop Stand", "qty": 1, "price": 45.00}],
                "total": 45.00,
                "status": "processing",
                "date": "2024-01-20",
                "payment_method": "credit_card",
            },
        }

        self.processed_refunds: set = set()
        self.escalation_tickets: dict = {}

    def get_customer(self, customer_id: str) -> dict | None:
        return self.customers.get(customer_id)

    def get_order(self, order_id: str) -> dict | None:
        return self.orders.get(order_id)

    def is_refund_processed(self, order_id: str) -> bool:
        return order_id in self.processed_refunds

    def process_refund(self, order_id: str) -> dict:
        self.processed_refunds.add(order_id)
        order = self.orders[order_id]
        order["status"] = "refunded"
        refund_id = "REF-" + "".join(random.choices(string.digits, k=6))
        return {
            "refund_id": refund_id,
            "order_id": order_id,
            "amount": order["total"],
            "status": "approved",
            "estimated_days": 5,
            "message": (
                f"Refund of ${order['total']:.2f} approved. "
                f"Refund ID: {refund_id}. "
                "Amount will be credited within 3–5 business days."
            ),
        }

    def create_escalation_ticket(self, reason: str) -> str:
        ticket_id = "TKT-" + "".join(random.choices(string.digits, k=6))
        self.escalation_tickets[ticket_id] = {
            "ticket_id": ticket_id,
            "reason": reason,
            "created_at": datetime.now().isoformat(),
            "status": "open",
        }
        return ticket_id
