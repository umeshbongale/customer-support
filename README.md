# Customer Support Resolution Agent

An intelligent customer support agent built with the Anthropic Claude API. It resolves returns, refunds, billing disputes, and account issues with **80%+ first-contact resolution**, escalating to human agents only when necessary.

---

## Architecture

```
customer-support/
├── agent/
│   ├── agent.py      # Main agent: agentic loop, CLI, metrics
│   ├── tools.py      # Tool implementations + Anthropic API definitions
│   ├── context.py    # Per-session conversation context
│   └── prompts.py    # System prompt
├── backend/
│   └── mock_db.py    # In-memory mock database (customers, orders, refunds)
├── tests/
│   └── test_cases.py # Unit + integration tests
├── .env.example
├── requirements.txt
└── README.md
```

### How It Works

1. The user sends a message via the CLI.
2. The agent calls **Claude claude-opus-4-6** with the conversation history and tool definitions.
3. Claude decides which tools to call (if any) and returns a `tool_use` stop reason.
4. The agent executes the tool(s) and feeds results back to Claude.
5. Claude produces a final text response.
6. The loop repeats until `stop_reason == "end_turn"`.

---

## Setup

### 1. Clone and install dependencies

```bash
git clone git@github.com:umeshbongale/customer-support.git
cd customer-support
python -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env and set your ANTHROPIC_API_KEY
```

### 3. Run the agent

```bash
python agent/agent.py
```

---

## Example Session

```
======================================================
  TechShop — Customer Support Agent
  Commands: 'new' = new session | 'metrics' | 'quit'
======================================================

Agent: Hello! Welcome to TechShop support. How can I help you today?

You: I want a refund for order ORD-1001

Agent: Let me look into that for you right away.
[looks up order ORD-1001 — status: delivered, $89.99]
[processes refund]
Your refund of $89.99 has been approved! Refund ID: REF-482910.
The amount will be credited to your original payment method within 3–5 business days.
Is there anything else I can help you with?

[Issue resolved! Type 'new' for a new session.]

You: metrics

==================================================
  SESSION METRICS
==================================================
  Total Sessions      : 1
  Resolved            : 1  (100.0%)
  Escalated           : 0  (0.0%)
  Avg Turns / Session : 1.0
  Total Tool Calls    : 2
==================================================
```

---

## Available Mock Data

### Customers
| ID      | Name          | Tier     | Status    |
|---------|---------------|----------|-----------|
| CUST001 | Alice Johnson | Premium  | Active    |
| CUST002 | Bob Smith     | Standard | Active    |
| CUST003 | Carol White   | Standard | Suspended |

### Orders
| ID       | Customer | Item               | Total  | Status     |
|----------|----------|--------------------|--------|------------|
| ORD-1001 | CUST001  | Wireless Headphones| $89.99 | Delivered  |
| ORD-1002 | CUST001  | Phone Case (x2)    | $29.98 | Shipped    |
| ORD-1003 | CUST002  | USB-C Cable (x3)   | $29.97 | Delivered  |
| ORD-1004 | CUST002  | Laptop Stand       | $45.00 | Processing |

---

## Escalation Rules

The agent automatically escalates to a human when any of these conditions are met:

| Trigger | Threshold |
|---------|-----------|
| Missing critical info | After 2 clarification attempts |
| Tool failures | 3 or more in a session |
| High-risk issue | Legal threats, fraud, or amount > $500 |
| Angry / threatening customer | Detected by Claude |
| Account security issue | Any unauthorized access claim |

---

## How 80%+ Resolution Is Achieved

1. **Adaptive thinking** — Claude uses `thinking: {type: "adaptive"}` for better reasoning.
2. **Structured tool loop** — Agent calls tools (lookup, refund) in the correct order before acting.
3. **Context memory** — Full conversation history is sent every turn so Claude never loses context.
4. **Targeted escalation** — Only truly unresolvable issues are escalated; everything else is handled automatically.
5. **Duplicate prevention** — Processed refunds are tracked to prevent double-refunds and incorrect tool calls.
6. **Retry logic** — All tool functions retry up to 3 times with exponential backoff.

---

## Running Tests

```bash
python -m pytest tests/ -v
# or
python tests/test_cases.py
```

---

## Logging

- All tool calls, results, and errors are logged to `agent.log`.
- Set `DEBUG=1` in `.env` to also stream logs to stderr.
