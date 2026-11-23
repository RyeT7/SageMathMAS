import json
import os
import time
import uuid

import requests
import websocket

BASE_URL = "https://sagecell.sagemath.org"
MAX_RETRIES = 2
DEFAULT_TIMEOUT = 90


def strip_fences(code: str) -> str:
    clean = code.strip()
    for fence in ("```python", "```sage", "```"):
        if clean.startswith(fence):
            clean = clean[len(fence):].rstrip("`").strip()
            break
    return clean


def run_sagecell_once(code: str, timeout: int = DEFAULT_TIMEOUT) -> tuple[str, str]:
    resp = requests.post(
        f"{BASE_URL}/kernel",
        headers={"User-Agent": "Mozilla/5.0", "Origin": BASE_URL},
        timeout=25,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"Kernel spawn failed with HTTP {resp.status_code}")

    kdata = resp.json()
    ws_url = f"{kdata['ws_url'].rstrip('/')}/kernel/{kdata['id']}/channels"
    ws = websocket.create_connection(ws_url, timeout=25)

    ws.send(json.dumps({
        "header": {
            "msg_id": str(uuid.uuid4()),
            "username": "sage",
            "session": str(uuid.uuid4()),
            "msg_type": "execute_request",
            "version": "5.0",
        },
        "metadata": {},
        "content": {
            "code": code,
            "silent": False,
            "store_history": False,
            "user_expressions": {},
            "allow_stdin": False,
        },
        "parent_header": {},
    }))

    stdout_parts, stderr_parts = [], []
    deadline = time.time() + timeout
    try:
        while True:
            remaining = deadline - time.time()
            if remaining <= 0:
                raise TimeoutError(f"SageMath execution exceeded {timeout}s timeout")
            ws.settimeout(remaining)
            msg = json.loads(ws.recv())
            mtype = msg.get("header", {}).get("msg_type")
            content = msg.get("content", {})
            if mtype == "stream":
                target = stdout_parts if content.get("name") == "stdout" else stderr_parts
                target.append(content.get("text", ""))
            elif mtype in ("execute_result", "display_data"):
                stdout_parts.append(content.get("data", {}).get("text/plain", "") + "\n")
            elif mtype == "error":
                stderr_parts.append("\n".join(content.get("traceback", [])))
            elif mtype == "status" and content.get("execution_state") == "idle":
                break
    finally:
        ws.close()

    return "".join(stdout_parts), "".join(stderr_parts)


def run_sagecell(code: str, timeout: int = DEFAULT_TIMEOUT, retries: int = MAX_RETRIES) -> tuple[str, str]:
    clean = strip_fences(code)
    last_err = ""
    for attempt in range(1, retries + 1):
        try:
            return run_sagecell_once(clean, timeout)
        except Exception as e:
            last_err = str(e)
            if attempt < retries:
                time.sleep(2 * attempt)
    raise RuntimeError(f"Kernel execution failed after {retries} attempts: {last_err}")


def sagecell_runner(script: str, timeout: float) -> tuple[str, str]:
    return run_sagecell(script, int(timeout) + 1, retries=3)


def select_runner(kind: str | None = None):
    kind = (kind or os.environ.get("VERIFIER_RUNNER") or "sagecell").strip().lower()
    if kind == "sagecell":
        return sagecell_runner
    if kind == "local":
        from verifier import local_runner
        return local_runner()
    raise ValueError(f"Unknown VERIFIER_RUNNER {kind!r}; use 'sagecell' or 'local'")
