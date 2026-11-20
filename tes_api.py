import requests
import json
import uuid
import websocket

BASE_URL = "https://sagecell.sagemath.org"
KERNEL_ENDPOINT = f"{BASE_URL}/kernel"

sage_code = """
var('x')
eq1 = (3-4*x)/7 > 3+2*x
eq2 = -(3-4*x)/7 > 3+2*x
sol1 = solve(eq1, x, solution_dict=True)
sol1
"""

def execute_sage_on_kernel(code):
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        'Origin': BASE_URL,
        'Referer': BASE_URL
    }
    
    print("Spawning a new SageMath computation kernel...")
    response = requests.post(KERNEL_ENDPOINT, headers=headers, timeout=30)
    
    if response.status_code != 200:
        print(f"Failed to spawn kernel. Status: {response.status_code}")
        print(response.text[:200])
        return None, None
        
    kernel_data = response.json()
    
    kernel_id = kernel_data["id"]
    base_ws_url = kernel_data["ws_url"]
    
    if not base_ws_url.endswith('/'):
        base_ws_url += '/'
    ws_url = f"{base_ws_url}kernel/{kernel_id}/channels"
    
    print(f"Kernel spawned successfully (ID: {kernel_id[:8]}). Opening WebSocket channel...")
    
    ws = websocket.create_connection(ws_url, timeout=20)
    
    session_id = str(uuid.uuid4())
    msg_id = str(uuid.uuid4())
    
    execute_request = {
        "header": {
            "msg_id": msg_id,
            "username": "sagecell",
            "session": session_id,
            "msg_type": "execute_request",
            "version": "5.0"
        },
        "metadata": {},
        "content": {
            "code": code,
            "silent": False,
            "store_history": False,
            "user_expressions": {},
            "allow_stdin": False
        },
        "parent_header": {}
    }
    
    ws.send(json.dumps(execute_request))
    
    stdout_output = []
    stderr_output = []
    
    try:
        while True:
            msg = json.loads(ws.recv())
            msg_type = msg.get("header", {}).get("msg_type")
            content = msg.get("content", {})
            
            if msg_type == "stream":
                if content.get("name") == "stdout":
                    stdout_output.append(content.get("text", ""))
                elif content.get("name") == "stderr":
                    stderr_output.append(content.get("text", ""))
                    
            elif msg_type in ("execute_result", "display_data"):
                data = content.get("data", {})
                if "text/plain" in data:
                    stdout_output.append(data["text/plain"] + "\n")
                    
            elif msg_type == "error":
                stderr_output.append("\n".join(content.get("traceback", [])))
            elif msg_type == "status" and content.get("execution_state") == "idle":
                break
    except Exception as e:
        print(f"Stream encountered an issue: {e}")
    finally:
        ws.close()
        
    return "".join(stdout_output), "".join(stderr_output)

stdout, stderr = execute_sage_on_kernel(sage_code)

if stdout:
    print("\n--- Execution Output ---")
    print(stdout.strip())
if stderr:
    print("\n--- System Execution Errors ---")
    print(stderr.strip())
