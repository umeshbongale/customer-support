"""
Test cases for the Customer Support Resolution Agent.

Run:  python -m pytest tests/ -v
  or: python tests/test_cases.py
"""

import json
import os
import sys
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent.context import ConversationContext
from agent.tools import escalate_to_human, get_customer, lookup_order, process_refund
from backend.mock_db import MockDatabase


# ---------------------------------------------------------------------------
# Tool unit tests
# ---------------------------------------------------------------------------

class TestGetCustomer(unittest.TestCase):

    def test_known_customer(self):
        result = get_customer("CUST001")
        self.assertTrue(result["success"])
        self.assertEqual(result["customer"]["name"], "Alice Johnson")
        self.assertEqual(result["customer"]["tier"], "premium")

    def test_unknown_customer(self):
        result = get_customer("CUST999")
        self.assertIn("error", result)
        self.assertNotIn("success", result)

    def test_suspended_customer(self):
        result = get_customer("CUST003")
        self.assertTrue(result["success"])
        self.assertEqual(result["customer"]["status"], "suspended")


class TestLookupOrder(unittest.TestCase):

    def test_delivered_order(self):
        result = lookup_order("ORD-1001")
        self.assertTrue(result["success"])
        self.assertEqual(result["order"]["status"], "delivered")

    def test_unknown_order(self):
        result = lookup_order("ORD-9999")
        self.assertIn("error", result)

    def test_processing_order(self):
        result = lookup_order("ORD-1004")
        self.assertTrue(result["success"])
        self.assertEqual(result["order"]["status"], "processing")


class TestProcessRefund(unittest.TestCase):

    def test_successful_refund(self):
        result = process_refund("ORD-1001")
        self.assertTrue(result["success"])
        self.assertIn("refund_id", result["refund"])
        self.assertEqual(result["refund"]["status"], "approved")

    def test_duplicate_refund_blocked(self):
        # First refund
        first = process_refund("ORD-1003")
        self.assertTrue(first["success"])
        # Second attempt must fail
        second = process_refund("ORD-1003")
        self.assertIn("error", second)
        self.assertIn("already", second["error"].lower())

    def test_refund_non_delivered_order(self):
        result = process_refund("ORD-1004")  # status: processing
        self.assertIn("error", result)

    def test_refund_unknown_order(self):
        result = process_refund("ORD-9999")
        self.assertIn("error", result)


class TestEscalateToHuman(unittest.TestCase):

    def test_creates_ticket(self):
        result = escalate_to_human("Customer threatened legal action regarding order ORD-1001.")
        self.assertTrue(result["success"])
        self.assertTrue(result["ticket_id"].startswith("TKT-"))

    def test_message_contains_ticket_id(self):
        result = escalate_to_human("Repeated tool failures.")
        self.assertIn(result["ticket_id"], result["message"])


# ---------------------------------------------------------------------------
# Context unit tests
# ---------------------------------------------------------------------------

class TestConversationContext(unittest.TestCase):

    def setUp(self):
        self.ctx = ConversationContext(session_id="TEST-001")

    def test_initial_state(self):
        self.assertIsNone(self.ctx.customer_id)
        self.assertIsNone(self.ctx.order_id)
        self.assertFalse(self.ctx.escalated)
        self.assertFalse(self.ctx.resolved)
        self.assertEqual(self.ctx.clarification_attempts, 0)
        self.assertEqual(self.ctx.tool_failures, 0)

    def test_add_user_message(self):
        self.ctx.add_message("user", "I want a refund")
        self.assertEqual(len(self.ctx.conversation_history), 1)
        self.assertEqual(self.ctx.conversation_history[0]["role"], "user")

    def test_add_action(self):
        self.ctx.add_action("refund_processed:ORD-1001")
        self.assertEqual(len(self.ctx.previous_actions), 1)
        self.assertEqual(self.ctx.previous_actions[0]["action"], "refund_processed:ORD-1001")

    def test_get_messages_returns_copy(self):
        self.ctx.add_message("user", "Hello")
        msgs = self.ctx.get_messages()
        msgs.append({"role": "extra", "content": "injected"})
        self.assertEqual(len(self.ctx.conversation_history), 1)

    def test_summary_contains_session_id(self):
        summary = self.ctx.summary()
        self.assertIn("TEST-001", summary)


# ---------------------------------------------------------------------------
# Mock database tests
# ---------------------------------------------------------------------------

class TestMockDatabase(unittest.TestCase):

    def setUp(self):
        self.db = MockDatabase()

    def test_get_existing_customer(self):
        c = self.db.get_customer("CUST001")
        self.assertIsNotNone(c)
        self.assertEqual(c["name"], "Alice Johnson")

    def test_get_nonexistent_customer(self):
        self.assertIsNone(self.db.get_customer("CUST999"))

    def test_refund_marks_order(self):
        self.db.process_refund("ORD-1001")
        self.assertTrue(self.db.is_refund_processed("ORD-1001"))

    def test_fresh_order_not_refunded(self):
        self.assertFalse(self.db.is_refund_processed("ORD-1002"))

    def test_escalation_ticket_stored(self):
        tid = self.db.create_escalation_ticket("Test reason")
        self.assertIn(tid, self.db.escalation_tickets)
        self.assertEqual(self.db.escalation_tickets[tid]["status"], "open")


# ---------------------------------------------------------------------------
# Agent integration scenarios (mocked Claude API)
# ---------------------------------------------------------------------------

class TestAgentScenarios(unittest.TestCase):
    """Validate agent behaviour using a mocked Anthropic client."""

    def _make_text_response(self, text: str) -> MagicMock:
        block = MagicMock()
        block.type = "text"
        block.text = text
        resp = MagicMock()
        resp.stop_reason = "end_turn"
        resp.content = [block]
        return resp

    def _make_tool_response(self, tool_name: str, tool_input: dict) -> MagicMock:
        block = MagicMock()
        block.type = "tool_use"
        block.id = "tu_001"
        block.name = tool_name
        block.input = tool_input
        resp = MagicMock()
        resp.stop_reason = "tool_use"
        resp.content = [block]
        return resp

    @patch("anthropic.Anthropic")
    def test_scenario_successful_refund(self, MockAnthropic):
        """Agent calls lookup_order then process_refund and resolves the issue."""
        from agent.agent import CustomerSupportAgent

        mock_client = MagicMock()
        MockAnthropic.return_value = mock_client

        mock_client.messages.create.side_effect = [
            self._make_tool_response("lookup_order", {"order_id": "ORD-1001"}),
            self._make_tool_response("process_refund", {"order_id": "ORD-1001"}),
            self._make_text_response(
                "Your refund of $89.99 has been processed successfully! "
                "Refund ID: REF-123456. Credit within 3–5 business days."
            ),
        ]

        os.environ["ANTHROPIC_API_KEY"] = "test-key"
        agent = CustomerSupportAgent()
        ctx = ConversationContext(session_id="s-refund")

        response = agent.chat("I want a refund for order ORD-1001", ctx)
        self.assertIsInstance(response, str)
        self.assertGreater(len(response), 0)
        # Tool calls were made
        self.assertEqual(mock_client.messages.create.call_count, 3)

    @patch("anthropic.Anthropic")
    def test_scenario_missing_order_clarification(self, MockAnthropic):
        """Agent asks for order ID when the user doesn't provide one."""
        from agent.agent import CustomerSupportAgent

        mock_client = MagicMock()
        MockAnthropic.return_value = mock_client

        mock_client.messages.create.return_value = self._make_text_response(
            "I'd be happy to help with your refund. Could you please provide your order ID?"
        )

        os.environ["ANTHROPIC_API_KEY"] = "test-key"
        agent = CustomerSupportAgent()
        ctx = ConversationContext(session_id="s-clarify")

        response = agent.chat("I want a refund", ctx)
        self.assertIn("order", response.lower())
        self.assertEqual(ctx.clarification_attempts, 1)

    @patch("anthropic.Anthropic")
    def test_scenario_escalation(self, MockAnthropic):
        """Agent escalates when tool failures exceed threshold."""
        from agent.agent import CustomerSupportAgent

        mock_client = MagicMock()
        MockAnthropic.return_value = mock_client

        mock_client.messages.create.side_effect = [
            self._make_tool_response(
                "escalate_to_human",
                {"reason": "Repeated failures resolving billing dispute."},
            ),
            self._make_text_response(
                "I've escalated your case to our senior support team. "
                "Ticket ID: TKT-999888. We'll be in touch within 24 hours."
            ),
        ]

        os.environ["ANTHROPIC_API_KEY"] = "test-key"
        agent = CustomerSupportAgent()
        ctx = ConversationContext(session_id="s-escalate")
        ctx.tool_failures = 3  # Pre-set to trigger escalation nudge

        response = agent.chat("I am furious! You charged me twice!", ctx)
        self.assertIsInstance(response, str)
        self.assertTrue(ctx.escalated)


# ---------------------------------------------------------------------------
# Order status check scenario
# ---------------------------------------------------------------------------

class TestOrderStatusCheck(unittest.TestCase):
    """Scenario: customer asks for status of an in-flight order (not refundable)."""

    def test_shipped_order_status(self):
        """lookup_order returns 'shipped' status correctly."""
        result = lookup_order("ORD-1002")
        self.assertTrue(result["success"])
        self.assertEqual(result["order"]["status"], "shipped")
        self.assertEqual(result["order"]["customer_id"], "CUST001")

    def test_refund_blocked_for_shipped_order(self):
        """process_refund must be rejected for an order that is not yet delivered."""
        result = process_refund("ORD-1002")  # status: shipped
        self.assertIn("error", result)
        self.assertNotIn("success", result)
        self.assertIn("delivered", result["error"].lower())

    def test_refund_blocked_for_processing_order(self):
        """process_refund must be rejected for an order still being processed."""
        result = process_refund("ORD-1004")  # status: processing
        self.assertIn("error", result)
        self.assertIn("delivered", result["error"].lower())

    @patch("anthropic.Anthropic")
    def test_agent_informs_customer_of_shipped_status(self, MockAnthropic):
        """Agent looks up the order and informs the customer it has shipped."""
        from agent.agent import CustomerSupportAgent

        mock_client = MagicMock()
        MockAnthropic.return_value = mock_client

        # First call: Claude requests lookup_order
        tool_block = MagicMock()
        tool_block.type = "tool_use"
        tool_block.id = "tu_status_01"
        tool_block.name = "lookup_order"
        tool_block.input = {"order_id": "ORD-1002"}

        tool_resp = MagicMock()
        tool_resp.stop_reason = "tool_use"
        tool_resp.content = [tool_block]

        # Second call: Claude returns status info
        text_block = MagicMock()
        text_block.type = "text"
        text_block.text = (
            "Your order ORD-1002 (Phone Case x2) has been shipped and is on its way! "
            "Please allow 3–5 business days for delivery. "
            "Note: refunds are only available after delivery."
        )
        end_resp = MagicMock()
        end_resp.stop_reason = "end_turn"
        end_resp.content = [text_block]

        mock_client.messages.create.side_effect = [tool_resp, end_resp]

        os.environ["ANTHROPIC_API_KEY"] = "test-key"
        agent = CustomerSupportAgent()
        ctx = ConversationContext(session_id="s-status")

        response = agent.chat("Where is my order ORD-1002?", ctx)

        self.assertIn("shipped", response.lower())
        self.assertFalse(ctx.resolved)   # Not resolved — no refund issued
        self.assertFalse(ctx.escalated)
        self.assertEqual(mock_client.messages.create.call_count, 2)


# ---------------------------------------------------------------------------

if __name__ == "__main__":
    unittest.main(verbosity=2)
