import json
import logging
import uuid
import httpx
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional, Tuple
from app.database import db_connection, get_db_connection
from app.services.secret_crypto import decrypt_secret_at_rest, encrypt_secret_at_rest

logger = logging.getLogger("qwen_collective.vps")

def get_vps_nodes() -> List[Dict[str, Any]]:
    from app.services.node_health import effective_health
    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM vps_nodes ORDER BY created_at DESC")
        rows = cursor.fetchall()
        infra_rows = {
            r["id"]: dict(r)
            for r in conn.execute("SELECT id, role, health_status, last_contact_at, is_enabled FROM infrastructure_nodes").fetchall()
        }
    results = []
    for r in rows:
        d = dict(r)
        if d.get("auth_token"):
            d["auth_token"] = decrypt_secret_at_rest(d["auth_token"])
        try:
            d["capabilities"] = json.loads(d.get("capabilities_json", "[]"))
        except Exception:
            d["capabilities"] = []
        n = infra_rows.get(d["id"])
        if n and n.get("last_contact_at"):
            if not bool(n.get("is_enabled", 1)):
                d["status"] = "disabled"
            else:
                eff = effective_health(n["role"], n["health_status"], n["last_contact_at"])
                d["status"] = "online" if eff == "online" else "offline"
            d["last_checked_at"] = n["last_contact_at"]
        results.append(d)
    return results

def get_vps_node_by_id(vps_id: str) -> Optional[Dict[str, Any]]:
    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM vps_nodes WHERE id = ?", (vps_id,))
        row = cursor.fetchone()
    if not row:
        return None
    d = dict(row)
    if d.get("auth_token"):
        d["auth_token"] = decrypt_secret_at_rest(d["auth_token"])
    try:
        d["capabilities"] = json.loads(d.get("capabilities_json", "[]"))
    except Exception:
        d["capabilities"] = []
    return d

from app.services.network_security import validate_endpoint_url

def register_vps_node(
    name: str,
    endpoint_url: str,
    auth_token: str,
    permission_policy: str = "approval_required"
) -> str:
    is_safe, reason = validate_endpoint_url(endpoint_url, allow_localhost=True)
    if not is_safe:
        raise ValueError(f"Invalid VPS endpoint: {reason}")

    vps_id = f"vps-{uuid.uuid4().hex[:8]}"
    now = datetime.now(timezone.utc).isoformat()
    encrypted_token = encrypt_secret_at_rest(auth_token.strip()) or ""
    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        INSERT INTO vps_nodes (
            id, name, endpoint_url, auth_token,
            status, capabilities_json, permission_policy,
            created_at, updated_at
        ) VALUES (?, ?, ?, ?, 'unknown', '["health_check", "echo_ping", "network_probe"]', ?, ?, ?)
        """, (vps_id, name.strip(), endpoint_url.strip(), encrypted_token, permission_policy, now, now))
        conn.commit()
    return vps_id

async def probe_vps_health(vps_id: str) -> Tuple[bool, List[str], str]:
    """
    Test VPS companion worker health and retrieve reported capabilities.
    Returns: (is_online, capabilities, status_message)
    """
    vps = get_vps_node_by_id(vps_id)
    if not vps:
        return False, [], "VPS node not found"
        
    url = vps["endpoint_url"].rstrip("/")
    token = vps["auth_token"]
    headers = {"Authorization": f"Bearer {token}"}
    now = datetime.now(timezone.utc).isoformat()

    new_status = "error"
    caps_out: List[str] = []
    online_out = False
    msg_out = ""

    try:
        async with httpx.AsyncClient(timeout=5.0, follow_redirects=False) as client:
            resp = await client.get(f"{url}/health", headers=headers)
            if resp.status_code == 200:
                data = resp.json()
                caps_out = data.get("capabilities", ["health_check", "echo_ping", "network_probe"])
                new_status = "online"
                online_out = True
                msg_out = "Online and healthy."
            elif resp.status_code in (401, 403):
                new_status = "error"
                msg_out = "Authentication rejected. Invalid auth token."
            else:
                new_status = "error"
                msg_out = f"VPS worker returned HTTP {resp.status_code}."
    except httpx.ConnectError:
        new_status = "offline"
        msg_out = "Connection refused. VPS companion worker is offline."
    except httpx.TimeoutException:
        new_status = "offline"
        msg_out = "Health check timed out."
    except Exception as e:
        new_status = "error"
        msg_out = f"Health check failed: {str(e)}"

    with db_connection() as conn:
        if online_out:
            conn.execute(
                """UPDATE vps_nodes
                      SET status = 'online',
                          capabilities_json = ?,
                          last_checked_at = ?,
                          updated_at = ?
                    WHERE id = ?""",
                (json.dumps(caps_out), now, now, vps_id),
            )
        else:
            conn.execute(
                "UPDATE vps_nodes SET status = ?, last_checked_at = ?, updated_at = ? WHERE id = ?",
                (new_status, now, now, vps_id),
            )
        conn.commit()
    return online_out, caps_out, msg_out

async def execute_vps_test_task(vps_id: str) -> Dict[str, Any]:
    """Execute a safe, harmless test task on the VPS companion worker."""
    vps = get_vps_node_by_id(vps_id)
    if not vps:
        return {"success": False, "error": "VPS node not found"}
        
    url = vps["endpoint_url"].rstrip("/")
    token = vps["auth_token"]
    headers = {"Authorization": f"Bearer {token}"}
    
    try:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=False) as client:
            resp = await client.post(
                f"{url}/tasks/execute",
                json={"task_type": "echo_ping", "payload": {"message": "Qwen Collective probe"}},
                headers=headers
            )
            if resp.status_code == 200:
                data = resp.json()
                return {"success": True, "result": data}
            else:
                return {"success": False, "error": f"VPS responded with status {resp.status_code}: {resp.text}"}
    except Exception as e:
        return {"success": False, "error": f"Failed to execute VPS test task: {str(e)}"}
