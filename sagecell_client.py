import base64
import json
import os
import re
import time
import uuid

import requests
import websocket

BASE_URL = "https://sagecell.sagemath.org"
MAX_RETRIES = 2
DEFAULT_TIMEOUT = 90
# the public server often takes over 25 s to spawn a kernel under load
CONNECT_TIMEOUT = 60
# main_v4 swallows kernel errors, so run_batch compares this counter before and after a run to spot an outage
outages = 0


def strip_fences(code: str) -> str:
    clean = code.strip()
    for fence in ("```python", "```sage", "```"):
        if clean.startswith(fence):
            clean = clean[len(fence):].rstrip("`").strip()
            break
    return clean


SHOW_HTML = re.compile(r"^\s*<html>\s*\\\((.*)\\\)\s*</html>\s*$", re.DOTALL)


def display_text(data: dict) -> str:
    if "text/markdown" in data:
        return data["text/markdown"]
    if "text/latex" in data:
        return data["text/latex"]
    if "text/image-filename" in data or "image/png" in data:
        return "[figure]"
    html = data.get("text/html")
    if html:
        m = SHOW_HTML.match(html)
        return f"${m.group(1).strip()}$" if m else re.sub(r"<[^>]+>", "", html)
    return data.get("text/plain", "")


def notebook_data(data: dict, fetch=None) -> dict:
    out = {}
    name = data.get("text/image-filename")
    if name and fetch is not None:
        content = fetch(name)
        if content:
            out["image/png"] = base64.b64encode(content).decode("ascii")
            out["text/plain"] = "<Figure>"
            return out
    if "image/png" in data:
        return {"image/png": data["image/png"], "text/plain": "<Figure>"}
    for mime in ("text/markdown", "text/latex"):
        if mime in data:
            out[mime] = data[mime]
    html = data.get("text/html")
    if html and not out:
        m = SHOW_HTML.match(html)
        if m:
            out["text/latex"] = f"$\\displaystyle {m.group(1).strip()}$"
        else:
            out["text/html"] = html
    out["text/plain"] = display_text(data) if out else data.get("text/plain", "")
    return out


def run_sagecell_events(code: str, timeout: int = DEFAULT_TIMEOUT, fetch_files: bool = False) -> list[dict]:
    resp = requests.post(
        f"{BASE_URL}/kernel",
        headers={"User-Agent": "Mozilla/5.0", "Origin": BASE_URL},
        timeout=CONNECT_TIMEOUT,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"Kernel spawn failed with HTTP {resp.status_code}")

    kdata = resp.json()
    ws_url = f"{kdata['ws_url'].rstrip('/')}/kernel/{kdata['id']}/channels"
    ws = websocket.create_connection(ws_url, timeout=CONNECT_TIMEOUT)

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

    def fetch(name):
        try:
            r = requests.get(f"{BASE_URL}/kernel/{kdata['id']}/files/{name}",
                             headers={"User-Agent": "Mozilla/5.0"}, timeout=CONNECT_TIMEOUT)
            return r.content if r.status_code == 200 else None
        except Exception:
            return None

    events = []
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
                events.append({"type": "stream", "name": content.get("name", "stdout"), "text": content.get("text", "")})
            elif mtype in ("execute_result", "display_data"):
                data = content.get("data", {})
                events.append({"type": "display", "text": display_text(data),
                               "data": notebook_data(data, fetch if fetch_files else None)})
            elif mtype == "error":
                events.append({"type": "error", "ename": content.get("ename", ""), "evalue": content.get("evalue", ""),
                               "text": "\n".join(content.get("traceback", []))})
            elif mtype == "status" and content.get("execution_state") == "idle":
                break
    finally:
        ws.close()
    return events


def events_text(events: list[dict]) -> tuple[str, str]:
    stdout_parts, stderr_parts = [], []
    for e in events:
        if e["type"] == "stream":
            (stdout_parts if e["name"] == "stdout" else stderr_parts).append(e["text"])
        elif e["type"] == "display":
            stdout_parts.append(e["text"] + "\n")
        else:
            stderr_parts.append(e["text"])
    return "".join(stdout_parts), "".join(stderr_parts)


def run_sagecell_once(code: str, timeout: int = DEFAULT_TIMEOUT) -> tuple[str, str]:
    return events_text(run_sagecell_events(code, timeout))


def run_sagecell_rich(code: str, timeout: int = DEFAULT_TIMEOUT, retries: int = MAX_RETRIES) -> list[dict]:
    clean = strip_fences(code)
    last_err = ""
    for attempt in range(1, retries + 1):
        try:
            return run_sagecell_events(clean, timeout, fetch_files=True)
        except Exception as e:
            last_err = str(e)
            if attempt < retries:
                time.sleep(5 * attempt)
    global outages
    outages += 1
    raise RuntimeError(f"Kernel execution failed after {retries} attempts: {last_err}")


def run_sagecell(code: str, timeout: int = DEFAULT_TIMEOUT, retries: int = MAX_RETRIES) -> tuple[str, str]:
    clean = strip_fences(code)
    last_err = ""
    for attempt in range(1, retries + 1):
        try:
            return run_sagecell_once(clean, timeout)
        except Exception as e:
            last_err = str(e)
            if attempt < retries:
                time.sleep(5 * attempt)
    global outages
    outages += 1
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
