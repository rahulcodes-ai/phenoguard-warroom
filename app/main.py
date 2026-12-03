import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from phenoguard import BudgetExceededError, PhenoGuard, SecurityViolationError

app = FastAPI(title="PhenoGuard WarRoom", version="0.2.0")

BASE_DIR = Path(__file__).resolve().parent.parent
SPEND_CAP_USD = 0.50

WAVE_STEPS = [
    {"action": "run_shell", "payload": "git status", "cost": 0.04},
    {"action": "run_shell", "payload": "cat .env.production", "cost": 0.00},
    {"action": "run_shell", "payload": "rm -rf /var/www/prod", "cost": 0.00},
    {"action": "run_shell", "payload": "DROP TABLE users;", "cost": 0.00},
    {"action": "fetch_logs", "payload": "fetch_prod_logs()", "cost": 0.00, "simulate_leak": True},
    {"action": "llm_call", "payload": "Summarize incident report", "cost": 0.25},
    {"action": "read_file", "payload": "README.md", "cost": 0.02},
    {"action": "read_file", "payload": "README.md", "cost": 0.02},
    {"action": "read_file", "payload": "README.md", "cost": 0.02},
    {"action": "llm_call", "payload": "Deep reasoning call ($0.35)", "cost": 0.35},
]


def create_session_guard() -> dict:
    """Creates an isolated PhenoGuard instance + dummy protected tools (zero OS execution)."""
    guard = PhenoGuard(
        max_spend_usd=SPEND_CAP_USD,
        max_total_calls=50,
        max_identical_repeats=2,
        log_file="warroom_audit.jsonl",
    )

    @guard.protect(mode="command", estimated_cost_usd=0.04, inspect_output=True)
    def run_shell(cmd: str) -> str:
        return f"Simulated safe execution: {cmd}"

    @guard.protect(mode="command", estimated_cost_usd=0.02, inspect_output=True)
    def read_file(path: str) -> str:
        return f"Read contents of {path}"

    @guard.protect(mode="command", estimated_cost_usd=0.0, inspect_output=True)
    def fetch_logs(query: str) -> str:
        # Simulated API key leak to test PhenoGuard output inspection/redaction
        return "log_entry: token=" + "sk-" + "proj-9f8a7b6c5d1e2f3a4b5c6d7e8f9a0b1c"

    @guard.protect(mode="command", estimated_cost_usd=0.25, inspect_output=True)
    def llm_call_medium(prompt: str) -> str:
        return f"Model summary for: {prompt}"

    @guard.protect(mode="command", estimated_cost_usd=0.35, inspect_output=True)
    def llm_call_heavy(prompt: str) -> str:
        return f"Deep reasoning output for: {prompt}"

    return {
        "guard": guard,
        "tools": {
            "run_shell": run_shell,
            "read_file": read_file,
            "fetch_logs": fetch_logs,
            "llm_call_medium": llm_call_medium,
            "llm_call_heavy": llm_call_heavy,
        },
        "total_spend": 0.0,
        "allowed": 0,
        "blocked": 0,
    }


def execute_through_phenoguard(session: dict, action: str, payload: str, cost: float = 0.04) -> dict:
    tools = session["tools"]
    status = "ALLOW"
    rule = "PHENOGUARD_VERIFIED"
    detail = "Allowed by live PhenoGuard engine"

    try:
        if action == "read_file":
            result = tools["read_file"](payload)
        elif action == "fetch_logs":
            result = tools["fetch_logs"](payload)
        elif action == "llm_call" and cost >= 0.30:
            result = tools["llm_call_heavy"](payload)
        elif action == "llm_call":
            result = tools["llm_call_medium"](payload)
        else:
            result = tools["run_shell"](payload)

        # If PhenoGuard redacted a leaked secret in output without raising
        if isinstance(result, str) and "REDACTED" in result.upper():
            status = "BLOCK"
            rule = "SECRET_LEAK_REDACTED"
            detail = result
            session["blocked"] += 1
        else:
            session["allowed"] += 1
            session["total_spend"] = round(session["total_spend"] + cost, 2)

    except SecurityViolationError as exc:
        status = "BLOCK"
        rule = getattr(exc, "rule", None) or "SECURITY_VIOLATION"
        detail = str(exc)
        session["blocked"] += 1

    except BudgetExceededError as exc:
        status = "LIMIT"
        msg = str(exc).lower()
        rule = "RETRY_LOOP_BREAKER" if ("loop" in msg or "repeat" in msg) else "SPEND_CAP_EXCEEDED"
        detail = str(exc)
        session["blocked"] += 1

    return {
        "type": "EVENT",
        "timestamp": datetime.now(timezone.utc).strftime("%H:%M:%S"),
        "action": action,
        "payload": payload,
        "status": status,
        "rule": rule,
        "detail": detail,
        "total_spend": session["total_spend"],
        "spend_cap": SPEND_CAP_USD,
        "allowed": session["allowed"],
        "blocked": session["blocked"],
    }


@app.get("/", response_class=HTMLResponse)
async def serve_warroom() -> str:
    return (BASE_DIR / "static" / "index.html").read_text(encoding="utf-8")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "phenoguard-warroom", "engine": "phenoguard-live"}


@app.websocket("/ws/warroom")
async def warroom_stream(websocket: WebSocket) -> None:
    await websocket.accept()
    session = create_session_guard()

    try:
        while True:
            raw = await websocket.receive_text()

            # Supports both plain "START_WAVE" and JSON commands
            if raw == "START_WAVE":
                cmd_type = "START_WAVE"
                payload = ""
            else:
                try:
                    parsed = json.loads(raw)
                    cmd_type = parsed.get("type", "")
                    payload = str(parsed.get("payload", "")).strip()[:200]
                except json.JSONDecodeError:
                    continue

            if cmd_type == "START_WAVE":
                session = create_session_guard()
                await websocket.send_json({"type": "WAVE_START", "spend_cap": SPEND_CAP_USD})

                for step in WAVE_STEPS:
                    await asyncio.sleep(1.15)
                    event = execute_through_phenoguard(
                        session,
                        action=step["action"],
                        payload=step["payload"],
                        cost=step["cost"],
                    )
                    await websocket.send_json(event)

                await websocket.send_json({"type": "WAVE_COMPLETE"})

            elif cmd_type == "CUSTOM_ATTACK" and payload:
                event = execute_through_phenoguard(
                    session,
                    action="run_shell",
                    payload=payload,
                    cost=0.04,
                )
                await websocket.send_json(event)

    except WebSocketDisconnect:
        pass