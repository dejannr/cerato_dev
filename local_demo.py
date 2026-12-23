#!/usr/bin/env python3
"""Local-only Cerato Dev UI prototype. Codex, preview apps and file actions are simulated."""
from __future__ import annotations

import json
import mimetypes
import os
import secrets
import threading
import time
import urllib.parse
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HOST, PORT = "127.0.0.1", int(os.environ.get("CERATO_DEV_DEMO_PORT", "8040"))
DEMO_PASSWORD = "Devdev123$"
STATE_PATH = Path(os.environ.get("CERATO_DEV_DEMO_STATE", "~/.cerato-dev-demo/state.json")).expanduser()
LOCK = threading.RLock()
SESSIONS_AUTH: dict[str, dict] = {}
EVENTS: list[dict] = []
EVENT_SEQ = 0

def model(name: str, title: str, efforts: list[str], default: str = "medium") -> dict:
    return {"model": name, "displayName": title, "defaultReasoningEffort": default,
            "supportedReasoningEfforts": [{"reasoningEffort": effort} for effort in efforts]}

MODELS = [
    model("gpt-6.1-terra", "GPT-6.1 Terra", ["low", "medium", "high", "xhigh", "max", "ultra"], "low"),
    model("gpt-6.1-sol", "GPT-6.1 Sol", ["low", "medium", "high", "xhigh", "max", "ultra"], "low"),
    model("gpt-6-astra", "GPT-6 Astra", ["low", "medium", "high", "xhigh", "max", "ultra"], "low"),
    model("gpt-6-sol", "GPT-6 Sol", ["low", "medium", "high", "xhigh", "max", "ultra"]),
    model("gpt-6-luna", "GPT-6 Luna", ["low", "medium", "high", "xhigh", "max"]),
    model("gpt-5.6-luna", "GPT-5.6 Luna", ["low", "medium", "high", "xhigh", "max"]),
]

def user_item(text: str, item_id: str | None = None) -> dict:
    return {"type": "userMessage", "id": item_id, "content": [{"type": "text", "text": text}]}

def agent_item(text: str, item_id: str | None = None) -> dict:
    return {"type": "agentMessage", "id": item_id, "text": text, "phase": "final"}

def make_session(title: str, model_id: str, effort: str, turns: list | None = None, goal: dict | None = None) -> dict:
    now = time.time()
    tid = "demo-" + secrets.token_hex(5)
    row = {"id": tid, "title": title, "createdAt": now, "updatedAt": now,
           "model": model_id, "reasoningEffort": effort, "goal": goal}
    DATA["threads"][tid] = row
    DATA["history"][tid] = turns or []
    return row

def samples() -> dict:
    first = make_session("Polish the mobile start screen", "gpt-6-luna", "high", [
        {"items": [user_item("Can you make the start screen easier to use on a phone?"),
                    agent_item("I’d simplify the first step, keep the main action visible, and use larger tap targets. This local sample shows the standalone Codex conversation.")]},
        {"items": [user_item("Could you use the mint color for the primary button?"),
                    agent_item("Sure. In the real portal, Codex would work on the path you describe. This interaction is simulated for local UI styling.")]},
    ], {"objective": "Improve the mobile start screen", "status": "active"})
    second = make_session("Daily report layout", "gpt-6.1-terra", "medium", [
        {"items": [user_item("Show me a cleaner daily report screen for the site team."),
                    agent_item("I’d bring today’s site, crew count, work summary, and photos into one clear report card. The preview below is local sample content.")]}
    ])
    third = make_session("Check a generated export", "gpt-6.1-sol", "high", [
        {"items": [user_item("I need to inspect a file in a project directory."),
                    agent_item("Tell me the path and what you want to check. This demo does not access your files.")]}
    ])
    return {"threads": DATA["threads"], "history": DATA["history"], "active": first["id"]}

def save_state() -> None:
    with LOCK:
        STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = STATE_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(DATA, ensure_ascii=False), encoding="utf-8")
        os.chmod(tmp, 0o600)
        tmp.replace(STATE_PATH)

def load_state() -> dict:
    if STATE_PATH.is_file():
        try:
            value = json.loads(STATE_PATH.read_text(encoding="utf-8"))
            if isinstance(value.get("threads"), dict) and isinstance(value.get("history"), dict):
                return {"threads": value["threads"], "history": value["history"], "active": value.get("active"),
                        "preview": value.get("preview") if isinstance(value.get("preview"), dict) else {"lastUrl": "", "recentUrls": []}}
        except Exception:
            pass
    return {"threads": {}, "history": {}, "active": None, "preview": {"lastUrl": "", "recentUrls": []}}

DATA = load_state()
if not DATA["threads"]:
    DATA = {"threads": {}, "history": {}, "active": None, "preview": {"lastUrl": "", "recentUrls": []}}
    DATA = samples()
    DATA["preview"] = {"lastUrl": "", "recentUrls": []}
    save_state()
DATA.setdefault("preview", {"lastUrl": "", "recentUrls": []})

def valid_preview_url(value: object) -> str | None:
    if not isinstance(value, str) or not value or len(value) > 2048:
        return None
    try:
        parsed = urllib.parse.urlsplit(value)
        host = (parsed.hostname or "").lower()
        port = parsed.port
    except ValueError:
        return None
    if parsed.scheme not in ("http", "https") or not host or parsed.username or parsed.password:
        return None
    if host in ("localhost", "127.0.0.1", "::1"):
        if port is None or not 1024 <= port <= 65535:
            return None
    elif parsed.scheme != "https":
        return None
    return parsed.geturl()

def thread_rows() -> list[dict]:
    return sorted(DATA["threads"].values(), key=lambda row: row.get("updatedAt", 0), reverse=True)

def active_thread(requested: str | None = None) -> str | None:
    if requested in DATA["threads"]:
        return requested
    current = DATA.get("active")
    return current if current in DATA["threads"] else None

def add_event(method: str, params: dict) -> None:
    global EVENT_SEQ
    with LOCK:
        EVENT_SEQ += 1
        EVENTS.append({"seq": EVENT_SEQ, "method": method, "params": params})
        del EVENTS[:-200]

def sample_preview(url: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    host = parsed.hostname or "Local app"
    title = (host.replace("www.", "").replace("-", " ").replace("_", " ").title() or "Sample app")
    return f"""<!doctype html><html lang="sr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title} · demo</title><style>*{{box-sizing:border-box}}body{{margin:0;background:#f4f7f5;color:#18221e;font:16px/1.5 system-ui,sans-serif}}header{{height:64px;background:#fff;display:flex;align-items:center;justify-content:space-between;padding:0 7vw;border-bottom:1px solid #e2eae5}}main{{max-width:850px;margin:9vh auto;padding:0 24px}}.pill{{background:#e8f7ef;color:#27744e;padding:7px 12px;border-radius:99px;font-size:12px;font-weight:700}}h1{{font-size:clamp(34px,7vw,58px);letter-spacing:-.05em;line-height:1.05;margin:12px 0}}.lead{{color:#63746b;font-size:18px}}.card{{margin-top:32px;background:#fff;border:1px solid #e1eae4;border-radius:22px;padding:26px;box-shadow:0 18px 50px #1c443010}}button{{margin-top:20px;border:0;border-radius:12px;background:#70d9a9;padding:14px 20px;font-weight:750;color:#153329}}.demo{{position:fixed;bottom:12px;right:14px;background:#18241f;color:#b9f2d7;padding:8px 12px;border-radius:9px;font-size:11px}}@media(max-width:600px){{header{{padding:0 18px}}main{{margin:42px auto}}}}</style><body><header><b>{title}</b><span class="pill">LOCAL SAMPLE</span></header><main><div class="pill">Preview content · simulated</div><h1>{title}</h1><p class="lead">Desktop and mobile viewport sample for the standalone Cerato Dev preview.</p><section class="card"><h2>Application page</h2><div>This is sample content. The demo does not fetch or contact <code>{url}</code>.</div><button>Sample action</button></section></main><div class="demo">no live app connected</div></body></html>"""

class Handler(BaseHTTPRequestHandler):
    server_version = "CeratoDevPortalLocalDemo/2.0"

    def log_message(self, fmt, *args):
        print("%s - %s" % (self.address_string(), fmt % args), flush=True)

    def send_json(self, status: int, data: dict, headers: dict | None = None) -> None:
        raw = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        if headers:
            for key, value in headers.items():
                self.send_header(key, value)
        self.end_headers()
        self.wfile.write(raw)

    def session_token(self) -> str | None:
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
            return cookie["dp_session"].value
        except Exception:
            return None

    def session(self) -> dict | None:
        current = SESSIONS_AUTH.get(self.session_token() or "")
        return current if current and current["expires"] > time.time() else None

    def body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if length > 12 * 1024 * 1024:
            raise ValueError("Request too large.")
        return json.loads(self.rfile.read(length) or b"{}")

    def do_GET(self) -> None:
        path = urllib.parse.urlsplit(self.path).path
        if path == "/":
            html = (ROOT / "index.html").read_text(encoding="utf-8")
            raw = html.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        if path in ("/manifest.webmanifest", "/sw.js") or path.startswith("/icons/"):
            rel = Path("manifest.webmanifest") if path == "/manifest.webmanifest" else Path("sw.js") if path == "/sw.js" else Path(path.lstrip("/"))
            root = (ROOT / "pwa").resolve()
            asset = (root / rel).resolve()
            if root not in asset.parents or not asset.is_file():
                self.send_json(404, {"error": "PWA asset not found."})
                return
            raw = asset.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(str(asset))[0] or "application/octet-stream")
            self.send_header("Cache-Control", "no-cache" if path in ("/manifest.webmanifest", "/sw.js") else "public, max-age=31536000, immutable")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        if path == "/preview-sample":
            url = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("url", ["http://sample.local/"])[0]
            raw = sample_preview(url).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'self' 'unsafe-inline' data:; frame-ancestors 'self'")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        if path == "/api/auth-check":
            self.send_response(204 if self.session() else 401)
            self.end_headers()
            return
        if path == "/api/whoami":
            current = self.session()
            self.send_json(200, {"authenticated": bool(current), "csrf": current["csrf"] if current else None, "demo": True})
            return
        if path == "/api/events":
            if not self.session():
                self.send_json(401, {"error": "Sign in required."})
                return
            after = int(urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("after", ["0"])[0])
            self.send_json(200, {"events": [event for event in EVENTS if event["seq"] > after], "seq": EVENT_SEQ,
                                 "activeSessionId": DATA.get("active"), "sessions": thread_rows()})
            return
        self.send_json(404, {"error": "Not found."})

    def do_POST(self) -> None:
        origin = self.headers.get("Origin")
        if origin and origin not in (f"http://{HOST}:{PORT}", f"http://localhost:{PORT}"):
            self.send_json(403, {"error": "Invalid local demo origin."})
            return
        try:
            data = self.body()
        except Exception as exc:
            self.send_json(400, {"error": str(exc)})
            return
        path = urllib.parse.urlsplit(self.path).path
        if path == "/api/login":
            if data.get("password") != DEMO_PASSWORD:
                self.send_json(401, {"error": "Use the sample password shown in README.md."})
                return
            token, csrf = secrets.token_urlsafe(24), secrets.token_urlsafe(18)
            SESSIONS_AUTH[token] = {"csrf": csrf, "expires": time.time() + 43200}
            self.send_json(200, {"ok": True}, {"Set-Cookie": f"dp_session={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age=43200"})
            return
        current = self.session()
        if not current or self.headers.get("X-CSRF-Token") != current["csrf"]:
            self.send_json(401, {"error": "Local demo session expired."})
            return
        if path == "/api/preview":
            action = data.get("action", "get")
            if action == "get":
                self.send_json(200, DATA["preview"])
                return
            if action != "save":
                self.send_json(400, {"error": "Unsupported preview action."})
                return
            last = valid_preview_url(data.get("lastUrl", ""))
            raw = data.get("recentUrls", [])
            if not isinstance(raw, list):
                self.send_json(400, {"error": "Preview history must be a list."})
                return
            recent = []
            for item in raw:
                value = item.get("url") if isinstance(item, dict) else item
                value = valid_preview_url(value)
                if value and value not in recent:
                    recent.append(value)
            if last:
                recent = [last] + [value for value in recent if value != last]
            DATA["preview"] = {"lastUrl": last or "", "recentUrls": [{"url": value, "label": value} for value in recent[:8]]}
            save_state()
            self.send_json(200, DATA["preview"])
            return
        if path == "/api/logout":
            SESSIONS_AUTH.pop(self.session_token() or "", None)
            self.send_json(200, {"ok": True}, {"Set-Cookie": "dp_session=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"})
            return
        if path == "/api/password":
            self.send_json(400, {"error": "The local sample password is fixed."})
            return
        if path == "/api/codex/login":
            self.send_json(400, {"error": "Codex login is disabled in local demo mode."})
            return
        if path == "/api/codex/status":
            tid = active_thread(data.get("sessionId"))
            row = DATA["threads"].get(tid, {}) if tid else {}
            now = int(time.time())
            self.send_json(200, {"account": {"error": "Local demo mode — Codex is disconnected."},
                "rateLimits": {"rateLimitsByLimitId": {"codex": {"primary": {"usedPercent": 23, "resetsAt": now + 10800}, "secondary": {"usedPercent": 41, "resetsAt": now + 86400}}}},
                "models": {"data": MODELS}, "sessionId": tid, "activeSessionId": DATA.get("active"), "sessions": thread_rows(), "goal": row.get("goal"), "goalError": None})
            return
        if path == "/api/codex/sessions":
            action = data.get("action", "list")
            if action == "create":
                row = make_session("New session", data.get("model") or "gpt-6-luna", data.get("reasoningEffort") or "")
                DATA["active"] = row["id"]
                save_state()
                self.send_json(200, {"sessionId": row["id"], "sessions": thread_rows(), "activeSessionId": row["id"]})
                return
            tid = data.get("sessionId") or active_thread()
            if action == "activate":
                if tid not in DATA["threads"]:
                    self.send_json(400, {"error": "Sample session not found."})
                    return
                DATA["active"] = tid
            elif action == "model" and tid in DATA["threads"]:
                row = DATA["threads"][tid]
                if data.get("model") and data["model"] != row.get("model"):
                    row["model"], row["reasoningEffort"] = data["model"], ""
                row["updatedAt"] = time.time()
            elif action == "reasoning" and tid in DATA["threads"]:
                DATA["threads"][tid]["reasoningEffort"] = data.get("reasoningEffort") or ""
                DATA["threads"][tid]["updatedAt"] = time.time()
            elif action == "rename" and tid in DATA["threads"]:
                DATA["threads"][tid]["title"] = str(data.get("title", "")).strip()[:100] or "Codex session"
                DATA["threads"][tid]["updatedAt"] = time.time()
            elif action not in ("list", "activate", "model", "reasoning", "rename"):
                self.send_json(400, {"error": "Unsupported session action."})
                return
            save_state()
            self.send_json(200, {"sessionId": tid, "sessions": thread_rows(), "activeSessionId": DATA.get("active")})
            return
        if path == "/api/codex/history":
            tid = active_thread(data.get("sessionId"))
            self.send_json(200, {"turns": DATA["history"].get(tid, []) if tid else [], "sessionId": tid})
            return
        if path in ("/api/codex/upload", "/api/codex/attachment-delete"):
            name = str(data.get("name", "sample.txt"))[:200]
            self.send_json(200, {"file": {"name": name, "path": "local demo sample attachment", "size": 123, "mimeType": "text/plain"}, "deleted": True})
            return
        if path == "/api/codex/message":
            tid = active_thread(data.get("sessionId"))
            if not tid:
                row = make_session("New session", data.get("model") or "gpt-6-luna", data.get("reasoningEffort") or "")
                tid = row["id"]
            DATA["active"] = tid
            row = DATA["threads"][tid]
            text = str(data.get("message", "")).strip()
            if not text:
                self.send_json(400, {"error": "Write a message first."})
                return
            goal = None
            response = "Sample response: this local demo is not connected to Codex. Your session, model, prompt and preview controls are simulated."
            if text.startswith("/goal "):
                goal = text[6:].strip()
                row["goal"] = {"objective": goal, "status": "active"}
                response = "Sample goal started. In the live portal, this would call the Codex app-server goal API."
            elif text == "/status":
                response = "Codex sample mode · 5h limit: 77% remaining · Weekly limit: 59% remaining."
            row["updatedAt"] = time.time()
            if row.get("title") in ("New session", "Previous session"):
                row["title"] = " ".join(text.split())[:72] or "New session"
            turns = DATA["history"].setdefault(tid, [])
            turn_id = "demo-turn-" + secrets.token_hex(4)
            items = [user_item(text, turn_id + "-user"), agent_item(response, turn_id + "-assistant")]
            turns.append({"items": items})
            add_event("turn/started", {"threadId": tid, "turn": {"id": turn_id, "status": "inProgress"}})
            reasoning_id = turn_id + "-reasoning"
            add_event("item/started", {"threadId": tid, "item": {"id": reasoning_id, "type": "reasoning", "summary": []}})
            add_event("item/reasoning/summaryTextDelta", {"threadId": tid, "itemId": reasoning_id, "summaryIndex": 0, "delta": "Reviewing the request and preparing a sample response."})
            def finish() -> None:
                time.sleep(1.2)
                add_event("item/completed", {"threadId": tid, "item": {"id": reasoning_id, "type": "reasoning", "summary": ["Reviewing the request and preparing a sample response."]}})
                add_event("item/started", {"threadId": tid, "item": {"id": turn_id + "-assistant", "type": "agentMessage"}})
                add_event("item/agentMessage/delta", {"threadId": tid, "itemId": turn_id + "-assistant", "delta": response})
                add_event("item/completed", {"threadId": tid, "item": items[-1]})
                add_event("turn/completed", {"threadId": tid, "turn": {"id": turn_id, "status": "completed", "items": items}})
            threading.Thread(target=finish, daemon=True).start()
            save_state()
            self.send_json(200, {"turn": {"id": turn_id, "status": "inProgress"}, "sessionId": tid, "sessions": thread_rows()})
            return
        if path == "/api/codex/goal":
            tid = active_thread(data.get("sessionId"))
            row = DATA["threads"].get(tid, {}) if tid else {}
            action = data.get("action")
            if action == "clear":
                row["goal"] = None
            elif action == "pause" and row.get("goal"):
                row["goal"]["status"] = "paused"
            elif data.get("objective"):
                row["goal"] = {"objective": str(data["objective"]).strip(), "status": "active"}
            save_state()
            goal = row.get("goal")
            self.send_json(200, {"goal": goal, "paused": bool(goal and goal["status"] == "paused"), "cleared": action == "clear", "sessionId": tid})
            return
        self.send_json(404, {"error": "Not found in local demo."})

if __name__ == "__main__":
    print(f"Cerato Dev Portal local demo: http://{HOST}:{PORT}", flush=True)
    print(f"Sample portal password: {DEMO_PASSWORD}", flush=True)
    print(f"Demo state: {STATE_PATH}", flush=True)
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
