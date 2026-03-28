"""
Customer Support Resolution Agent — TechShop
Run: python agent/agent.py
"""

import json
import logging
import os
import sys
import uuid

import anthropic
from dotenv import load_dotenv

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent.context import ConversationContext
from agent.prompts import SYSTEM_PROMPT
from agent.tools import TOOL_DEFINITIONS, TOOL_FUNCTIONS

load_dotenv()

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

_log_handlers: list[logging.Handler] = [logging.FileHandler("agent.log")]
if os.getenv("DEBUG"):
    _log_handlers.append(logging.StreamHandler(sys.stderr))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=_log_handlers,
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------

class Metrics:
    def __init__(self):
        self.total_sessions = 0
        self.resolved = 0
        self.escalated = 0
        self.total_turns = 0
        self.total_tool_calls = 0

    def record(self, ctx: ConversationContext) -> None:
        self.total_sessions += 1
        self.total_turns += sum(
            1 for m in ctx.conversation_history if m["role"] == "user"
        )
        self.total_tool_calls += len(ctx.previous_actions)
        if ctx.resolved:
            self.resolved += 1
        if ctx.escalated:
            self.escalated += 1

    def report(self) -> str:
        if self.total_sessions == 0:
            return "No sessions recorded yet."
        res_pct = self.resolved / self.total_sessions * 100
        esc_pct = self.escalated / self.total_sessions * 100
        avg_turns = self.total_turns / self.total_sessions
        return (
            f"\n{'='*52}\n"
            f"  SESSION METRICS\n"
            f"{'='*52}\n"
            f"  Total Sessions      : {self.total_sessions}\n"
            f"  Resolved            : {self.resolved}  ({res_pct:.1f}%)\n"
            f"  Escalated           : {self.escalated}  ({esc_pct:.1f}%)\n"
            f"  Avg Turns / Session : {avg_turns:.1f}\n"
            f"  Total Tool Calls    : {self.total_tool_calls}\n"
            f"{'='*52}"
        )


# ---------------------------------------------------------------------------
# Agent
# ---------------------------------------------------------------------------

class CustomerSupportAgent:

    MAX_LOOP_ITERATIONS = 10
    CLARIFICATION_KEYWORDS = (
        "please provide", "could you share", "what is your",
        "can you tell me", "i need your", "please share",
    )

    def __init__(self):
        self.client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        self.model = "claude-opus-4-6"
        self.metrics = Metrics()

    # ------------------------------------------------------------------
    # Tool execution
    # ------------------------------------------------------------------

    def _execute_tool(
        self, tool_name: str, tool_input: dict, ctx: ConversationContext
    ) -> str:
        logger.info("Tool call: %s  input=%s", tool_name, tool_input)
        fn = TOOL_FUNCTIONS.get(tool_name)
        if not fn:
            return json.dumps({"error": f"Unknown tool: {tool_name}"})

        try:
            result = fn(**tool_input)
        except Exception as exc:
            logger.exception("Tool %s raised an exception", tool_name)
            ctx.tool_failures += 1
            ctx.add_action(f"tool_exception:{tool_name}")
            return json.dumps({"error": f"Tool execution failed: {exc}"})

        # Update context from result
        if tool_name == "get_customer" and result.get("success"):
            ctx.customer_id = result["customer"]["customer_id"]
        elif tool_name == "lookup_order" and result.get("success"):
            ctx.order_id = result["order"]["order_id"]
        elif tool_name == "process_refund" and result.get("success"):
            ctx.resolved = True
            ctx.add_action(f"refund_processed:{tool_input.get('order_id')}")
        elif tool_name == "escalate_to_human" and result.get("success"):
            ctx.escalated = True
            ctx.add_action(f"escalated:{result.get('ticket_id')}")

        if result.get("error"):
            ctx.tool_failures += 1
            ctx.add_action(f"tool_failure:{tool_name}")
        else:
            ctx.add_action(f"tool_success:{tool_name}")

        logger.info("Tool result: %s", result)
        return json.dumps(result)

    # ------------------------------------------------------------------
    # Agentic loop
    # ------------------------------------------------------------------

    def _run_loop(self, ctx: ConversationContext) -> str:
        """Run the tool-calling loop for one user turn; return final text."""
        for iteration in range(1, self.MAX_LOOP_ITERATIONS + 1):
            messages = ctx.get_messages()

            # Inject system nudge when thresholds are hit
            nudge = None
            if ctx.tool_failures >= 3 and not ctx.escalated:
                nudge = "[SYSTEM: Tool failure limit reached. Escalate to human agent now.]"
            elif ctx.clarification_attempts >= 2 and not ctx.escalated:
                nudge = "[SYSTEM: Clarification attempt limit reached. Escalate to human agent now.]"

            if nudge:
                messages = messages + [{"role": "user", "content": nudge}]

            response = self.client.messages.create(
                model=self.model,
                max_tokens=4096,
                system=SYSTEM_PROMPT,
                tools=TOOL_DEFINITIONS,
                messages=messages,
                thinking={"type": "adaptive"},
            )

            logger.info(
                "Iteration %d — stop_reason=%s  blocks=%d",
                iteration, response.stop_reason, len(response.content),
            )

            if response.stop_reason == "end_turn":
                text = "".join(
                    b.text for b in response.content
                    if getattr(b, "type", None) == "text"
                )
                ctx.add_message("assistant", response.content)

                # Track clarification attempts
                if any(kw in text.lower() for kw in self.CLARIFICATION_KEYWORDS):
                    ctx.clarification_attempts += 1

                return text

            elif response.stop_reason == "tool_use":
                ctx.add_message("assistant", response.content)

                tool_results = [
                    {
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": self._execute_tool(block.name, block.input, ctx),
                    }
                    for block in response.content
                    if getattr(block, "type", None) == "tool_use"
                ]
                ctx.add_message("user", tool_results)

            else:
                logger.warning("Unexpected stop_reason: %s", response.stop_reason)
                break

        return (
            "I'm sorry, I was unable to complete your request automatically. "
            "I've flagged your case for our support team."
        )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def chat(self, user_message: str, ctx: ConversationContext) -> str:
        ctx.add_message("user", user_message)
        return self._run_loop(ctx)

    # ------------------------------------------------------------------
    # CLI
    # ------------------------------------------------------------------

    def run_cli(self) -> None:
        print("\n" + "=" * 60)
        print("  TechShop — Customer Support Agent")
        print("  Commands: 'new' = new session | 'metrics' | 'quit'")
        print("=" * 60 + "\n")

        ctx = ConversationContext(session_id=str(uuid.uuid4())[:8])
        print("Agent: Hello! Welcome to TechShop support. How can I help you today?\n")

        while True:
            try:
                user_input = input("You: ").strip()
            except (EOFError, KeyboardInterrupt):
                self._end_session(ctx)
                print("\nAgent: Thank you for contacting TechShop. Goodbye!")
                break

            if not user_input:
                continue

            cmd = user_input.lower()

            if cmd == "quit":
                self._end_session(ctx)
                print("Agent: Thank you for contacting TechShop. Goodbye!")
                break

            if cmd == "new":
                self._end_session(ctx)
                ctx = ConversationContext(session_id=str(uuid.uuid4())[:8])
                print("\n" + "-" * 40 + "\nNew session started.\n" + "-" * 40)
                print("Agent: Hello! How can I help you today?\n")
                continue

            if cmd == "metrics":
                print(self.metrics.report())
                continue

            print("Agent: ", end="", flush=True)
            try:
                response = self.chat(user_input, ctx)
                print(response + "\n")

                if ctx.escalated:
                    print("[Session escalated — starting a new session.]\n")
                    self._end_session(ctx)
                    ctx = ConversationContext(session_id=str(uuid.uuid4())[:8])
                elif ctx.resolved:
                    print("[Issue resolved! Type 'new' for a new session.]\n")

            except anthropic.AuthenticationError:
                print("Error: Invalid API key. Set ANTHROPIC_API_KEY and retry.")
                break
            except anthropic.RateLimitError:
                print("Rate limited. Please wait a moment and try again.")
            except anthropic.APIConnectionError:
                print("Connection error. Please check your internet.")
            except Exception:
                logger.exception("Unexpected error during chat")
                print("An unexpected error occurred. Please try again.")

        logger.info("CLI exited. %s", self.metrics.report())

    def _end_session(self, ctx: ConversationContext) -> None:
        self.metrics.record(ctx)
        logger.info("Session ended: %s", ctx.summary())


if __name__ == "__main__":
    agent = CustomerSupportAgent()
    agent.run_cli()
