#!/usr/bin/env python3
"""Local UI demo for the Cerato Dev Portal. All repository and Codex actions are simulated."""
from __future__ import annotations

import json
import mimetypes
import secrets
import threading
import time
import urllib.parse
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"
PORT = 8040
DEMO_PASSWORD = "Devdev123$"
SESSIONS: dict[str, dict] = {}
GOALS: dict[str, dict | None] = {}
EVENTS: dict[str, list[dict]] = {}
PREVIEWS = {"do_milion": True, "cerato_lux": True}

def model(name: str, title: str, efforts: list[str], default: str = "medium") -> dict:
    return {
        "model": name,
        "displayName": title,
        "defaultReasoningEffort": default,
        "supportedReasoningEfforts": [
            {"reasoningEffort": effort} for effort in efforts
        ],
    }

MODELS = [
    model("gpt-6.1-terra", "GPT-6.1 Terra", ["low", "medium", "high", "xhigh", "max", "ultra"], "low"),
    model("gpt-6.1-sol", "GPT-6.1 Sol", ["low", "medium", "high", "xhigh", "max", "ultra"], "low"),
    model("gpt-6-astra", "GPT-6 Astra", ["low", "medium", "high", "xhigh", "max", "ultra"], "low"),
    model("gpt-6-sol", "GPT-6 Sol", ["low", "medium", "high", "xhigh", "max", "ultra"]),
    model("gpt-6-luna", "GPT-6 Luna", ["low", "medium", "high", "xhigh", "max"]),
    model("gpt-5.6-luna", "GPT-5.6 Luna", ["low", "medium", "high", "xhigh", "max"]),
]

REPOS = [
    {
        "id": "do_milion",
        "name": "do_milion",
        "branch": "main",
        "status": "## main\n M src/App.tsx\n M src/styles.css",
        "remote": "demo://github.com/dejannr/do_milion.git",
        "viewer": "/preview/do_milion",
        "preview": True,
    },
    {
        "id": "cerato_lux",
        "name": "cerato_lux",
        "branch": "main",
        "status": "## main\n M frontend/src/App.jsx\n M frontend/src/styles.css",
        "remote": "demo://github.com/dejannr/cerato-lux.git",
        "viewer": "/preview/cerato_lux/",
        "preview": True,
    },
]
REPO_BY_ID = {repo["id"]: repo for repo in REPOS}

def new_thread(repo: str, title: str, model_id: str, effort: str, turns: list | None = None) -> dict:
    now = time.time()
    tid = "demo-" + repo.replace("_", "-") + "-" + secrets.token_hex(4)
    row = {
        "id": tid,
        "title": title,
        "createdAt": now,
        "updatedAt": now,
        "model": model_id,
        "reasoningEffort": effort,
    }
    SESSIONS[repo]["threads"][tid] = row
    SESSIONS[repo]["history"][tid] = turns or []
    return row

def user_item(text: str) -> dict:
    return {"type": "userMessage", "content": [{"type": "text", "text": text}]}

def agent_item(text: str) -> dict:
    return {"type": "agentMessage", "text": text, "phase": "final"}

SESSIONS = {
    "do_milion": {"threads": {}, "history": {}, "active": None},
    "cerato_lux": {"threads": {}, "history": {}, "active": None},
}
do_turns = [
    {"items": [
        user_item("Can you make the start screen easier to use on a phone?"),
        agent_item("I’d simplify the first step, keep the main action visible, and use larger tap targets. This local demo shows how the Codex conversation appears in the portal."),
    ]},
    {"items": [
        user_item("Could you use the mint color for the primary button?"),
        agent_item("Sure. In the real portal, Codex would edit the selected repository. Here the sample interaction is simulated."),
    ]},
]
lux_turns = [
    {"items": [
        user_item("Show me a cleaner daily report screen for the site team."),
        agent_item("I’d bring today’s site, crew count, work summary, and photos into one clear report card. The local preview below is sample content for styling."),
    ]},
]
do_session = new_thread("do_milion", "Polish mobile start screen", "gpt-6-luna", "high", do_turns)
lux_session = new_thread("cerato_lux", "Daily report layout", "gpt-6.1-terra", "medium", lux_turns)
SESSIONS["do_milion"]["active"] = do_session["id"]
SESSIONS["cerato_lux"]["active"] = lux_session["id"]
GOALS.update({
    "do_milion": {"objective": "Improve the mobile start screen", "status": "active"},
    "cerato_lux": None,
})
for repo in REPOS:
    EVENTS[repo["id"]] = []

def sessions(repo: str) -> list[dict]:
    rows = list(SESSIONS[repo]["threads"].values())
    return sorted(rows, key=lambda row: row.get("updatedAt", 0), reverse=True)

def active_thread(repo: str, requested: str | None = None) -> str | None:
    state = SESSIONS[repo]
    if requested in state["threads"]:
        return requested
    return state["active"]

def add_event(repo: str, method: str, params: dict) -> None:
    stream = EVENTS[repo]
    stream.append({"seq": (stream[-1]["seq"] + 1 if stream else 1), "method": method, "params": params})
    del stream[:-100]

def sample_preview(repo: str) -> str:
    if repo == "do_milion":
        title = "Do Milion"
        subtitle = "Koliko znaš? Igraj i osvoji milion."
        card_title = "Spreman za izazov?"
        action = "Započni igru"
        detail = "10 pitanja · 4 odgovora · 1 milion poena"
        accent = "#70e2b1"
        extra = '<div class="stats"><div><b>12.480</b><span>igrača danas</span></div><div><b>8/10</b><span>tvoj rekord</span></div></div>'
    else:
        title = "Cerato Lux"
        subtitle = "Dnevni izveštaji sa gradilišta"
        card_title = "Gradilište Novi Beograd"
        action = "Novi dnevni izveštaj"
        detail = "Danas · 12 radnika · 3 vozila"
        accent = "#78d9ad"
        extra = '<div class="stats"><div><b>12</b><span>radnika</span></div><div><b>3</b><span>vozila</span></div></div>'
    return f"""<!doctype html><html lang="sr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} · Local sample</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#f4f7f5;color:#18221e;font:16px/1.5 Inter,system-ui,sans-serif}}
header{{height:68px;background:#fff;display:flex;align-items:center;justify-content:space-between;padding:0 7vw;border-bottom:1px solid #e2eae5}}
.brand{{font-size:21px;font-weight:800;color:#1d3f32}}.pill{{background:#e8f7ef;color:#27744e;padding:8px 14px;border-radius:99px;font-size:13px;font-weight:700}}
main{{max-width:850px;margin:80px auto;padding:0 24px}}.eyebrow{{color:#378664;font-weight:700;letter-spacing:.08em;text-transform:uppercase;font-size:12px}}
h1{{font-size:clamp(34px,7vw,58px);letter-spacing:-.05em;line-height:1.05;margin:12px 0}}.lead{{color:#63746b;font-size:18px}}
.card{{margin-top:36px;background:#fff;border:1px solid #e1eae4;border-radius:24px;padding:28px;box-shadow:0 18px 50px #1c443010}}
.card h2{{margin:0 0 4px;font-size:24px}}.muted{{color:#6e7d75}}button{{margin-top:22px;border:0;border-radius:13px;background:{accent};padding:15px 21px;font-weight:800;font-size:16px;color:#153329}}
.stats{{display:flex;gap:14px;margin-top:24px}}.stats div{{background:#f4f8f5;border-radius:14px;padding:16px 20px;min-width:130px}}.stats b,.stats span{{display:block}}.stats b{{font-size:21px}}.stats span{{color:#718077;font-size:13px}}.demo{{position:fixed;bottom:12px;right:14px;background:#18241f;color:#b9f2d7;padding:8px 12px;border-radius:9px;font-size:11px}}
@media(max-width:600px){{header{{padding:0 18px}}main{{margin:42px auto}}.card{{padding:20px}}.stats{{gap:8px}}.stats div{{min-width:0;flex:1;padding:12px}}}}
</style><body><header><div class="brand">{title}</div><span class="pill">LOCAL SAMPLE</span></header><main><div class="eyebrow">Preview content</div><h1>{subtitle}</h1><p class="lead">A sample page for desktop and mobile styling.</p><section class="card"><h2>{card_title}</h2><div class="muted">{detail}</div>{extra}<button>{action}</button></section></main><div class="demo">Sample preview · no live data</div></body></html>"""

class Handler(BaseHTTPRequestHandler):
    server_version = "CeratoDevPortalLocalDemo/1.0"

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

    def session(self) -> dict | None:
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
            token = cookie["dp_session"].value
            return SESSIONS_AUTH.get(token)
        except Exception:
            return None

    def body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if length > 12 * 1024 * 1024:
            raise ValueError("Request too large.")
        return json.loads(self.rfile.read(length) or b"{}")

    def do_GET(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        if path == "/":
            html = (ROOT / "index.html").read_text()
            marker = '<span id="who" class="small muted">Private workspace</span>'
            badge = '<span class="demo-badge" title="Codex, Git and previews use sample data">Demo</span>' + marker
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(html.replace(marker, badge, 1).encode())))
            self.end_headers()
            self.wfile.write(html.replace(marker, badge, 1).encode())
            return
        if path in ("/manifest.webmanifest", "/sw.js") or path.startswith("/icons/"):
            relative = Path("manifest.webmanifest") if path == "/manifest.webmanifest" else Path("sw.js") if path == "/sw.js" else Path(path.lstrip("/"))
            asset_root = (ROOT / "pwa").resolve()
            asset = (asset_root / relative).resolve()
            if asset_root not in asset.parents or not asset.is_file():
                self.send_json(404, {"error": "PWA asset not found."})
                return
            content = asset.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(str(asset))[0] or "application/octet-stream")
            self.send_header("Cache-Control", "no-cache" if path in ("/manifest.webmanifest", "/sw.js") else "public, max-age=31536000, immutable")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)
            return
        if path == "/api/auth-check":
            self.send_response(204 if self.session() else 401)
            self.end_headers()
            return
        if path == "/api/whoami":
            current = self.session()
            self.send_json(200, {"authenticated": bool(current), "csrf": current["csrf"] if current else None, "demo": True})
            return
        if path.startswith("/preview/"):
            repo = "do_milion" if "do_milion" in path else "cerato_lux"
            page = sample_preview(repo).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Security-Policy", "default-src 'self' 'unsafe-inline' data:; frame-ancestors 'self'")
            self.send_header("Content-Length", str(len(page)))
            self.end_headers()
            self.wfile.write(page)
            return
        if path.startswith("/api/events/"):
            if not self.session():
                self.send_json(401, {"error": "Sign in required."})
                return
            repo = path.rsplit("/", 1)[-1]
            if repo not in REPO_BY_ID:
                self.send_json(404, {"error": "Unknown repository."})
                return
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            after = int(query.get("after", ["0"])[0])
            events = [event for event in EVENTS[repo] if event["seq"] > after]
            self.send_json(200, {"events": events, "seq": EVENTS[repo][-1]["seq"] if EVENTS[repo] else 0, "activeSessionId": SESSIONS[repo]["active"]})
            return
        if path == "/api/repos":
            if not self.session():
                self.send_json(401, {"error": "Sign in required."})
                return
            self.send_json(200, {"repos": REPOS})
            return
        if path.startswith("/api/"):
            if not self.session():
                self.send_json(401, {"error": "Sign in required."})
                return
            self.send_json(404, {"error": "Not found in local demo."})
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
        path = urllib.parse.urlparse(self.path).path
        if path == "/api/login":
            if data.get("password") != DEMO_PASSWORD:
                self.send_json(401, {"error": "Use the sample password shown in README.md."})
                return
            token = secrets.token_urlsafe(24)
            csrf = secrets.token_urlsafe(18)
            SESSIONS_AUTH[token] = {"csrf": csrf, "expires": time.time() + 43200}
            self.send_json(200, {"ok": True}, {"Set-Cookie": f"dp_session={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age=43200"})
            return
        current = self.session()
        if not current or current["expires"] < time.time() or self.headers.get("X-CSRF-Token") != current["csrf"]:
            self.send_json(401, {"error": "Local demo session expired."})
            return
        if path == "/api/logout":
            token = self.session_token()
            SESSIONS_AUTH.pop(token, None)
            self.send_json(200, {"ok": True}, {"Set-Cookie": "dp_session=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"})
            return
        if path == "/api/password":
            self.send_json(400, {"error": "The local sample password is fixed."})
            return
        repo = data.get("repo")
        if repo not in REPO_BY_ID:
            self.send_json(400, {"error": "Select a sample repository."})
            return
        if path == "/api/codex/status":
            state = SESSIONS[repo]
            tid = active_thread(repo, data.get("sessionId"))
            now = int(time.time())
            status = {
                "account": {"error": "Local demo mode — Codex is disconnected."},
                "rateLimits": {"rateLimitsByLimitId": {"codex": {
                    "primary": {"usedPercent": 23, "resetsAt": now + 10800},
                    "secondary": {"usedPercent": 41, "resetsAt": now + 86400},
                }}},
                "models": {"data": MODELS},
                "sessionId": tid,
                "activeSessionId": state["active"],
                "sessions": sessions(repo),
                "goal": GOALS[repo],
                "goalError": None,
            }
            self.send_json(200, status)
            return
        if path == "/api/codex/login":
            self.send_json(400, {"error": "Codex login is disabled in local demo mode."})
            return
        if path == "/api/codex/sessions":
            action = data.get("action", "list")
            state = SESSIONS[repo]
            if action == "create":
                model_id = data.get("model") or "gpt-6-luna"
                row = new_thread(repo, "New session", model_id, data.get("reasoningEffort") or "", [])
                state["active"] = row["id"]
                self.send_json(200, {"sessionId": row["id"], "sessions": sessions(repo), "activeSessionId": row["id"]})
                return
            if action == "activate":
                tid = data.get("sessionId")
                if tid not in state["threads"]:
                    self.send_json(400, {"error": "Sample session not found."})
                    return
                state["active"] = tid
                self.send_json(200, {"sessionId": tid, "sessions": sessions(repo), "activeSessionId": tid})
                return
            tid = active_thread(repo, data.get("sessionId"))
            if action in ("model", "reasoning"):
                if not tid:
                    self.send_json(400, {"error": "Create a sample session first."})
                    return
                row = state["threads"][tid]
                if action == "model":
                    selected_model = data.get("model")
                    if selected_model and selected_model != row.get("model"):
                        row["reasoningEffort"] = None
                    if selected_model:
                        row["model"] = selected_model
                else:
                    row["reasoningEffort"] = data.get("reasoningEffort") or None
                row["updatedAt"] = time.time()
            self.send_json(200, {"sessions": sessions(repo), "activeSessionId": state["active"], "sessionId": tid})
            return
        if path == "/api/codex/history":
            tid = active_thread(repo, data.get("sessionId"))
            self.send_json(200, {"turns": SESSIONS[repo]["history"].get(tid, []) if tid else [], "sessionId": tid})
            return
        if path == "/api/codex/thread":
            tid = active_thread(repo, data.get("sessionId"))
            if not tid:
                row = new_thread(repo, "New session", data.get("model") or "gpt-6-luna", "", [])
                SESSIONS[repo]["active"] = row["id"]
                tid = row["id"]
            self.send_json(200, {"sessionId": tid})
            return
        if path == "/api/codex/message":
            state = SESSIONS[repo]
            tid = active_thread(repo, data.get("sessionId"))
            if not tid:
                row = new_thread(repo, "New session", data.get("model") or "gpt-6-luna", data.get("reasoningEffort") or "", [])
                state["active"] = row["id"]
                tid = row["id"]
            state["active"] = tid
            text = str(data.get("message", "")).strip()
            if not text:
                self.send_json(400, {"error": "Write a message first."})
                return
            response = "Sample response: this local demo is not connected to Codex. Your message and the selected model are displayed here so you can style the portal."
            items = [user_item(text), agent_item(response)]
            state["history"].setdefault(tid, []).append({"items": items})
            row = state["threads"][tid]
            row["updatedAt"] = time.time()
            if row.get("title") == "New session":
                row["title"] = text[:72]
            turn_id = "demo-turn-" + secrets.token_hex(4)
            add_event(repo, "turn/started", {"threadId": tid, "turn": {"id": turn_id, "status": "inProgress"}})
            reasoning_id = turn_id + "-reasoning"
            add_event(repo, "item/started", {"threadId": tid, "item": {"id": reasoning_id, "type": "reasoning", "summary": []}})
            add_event(repo, "item/reasoning/summaryTextDelta", {"threadId": tid, "itemId": reasoning_id, "summaryIndex": 0, "delta": "Reviewing the mobile layout and identifying the next change."})
            def finish_demo_turn():
                time.sleep(3)
                add_event(repo, "item/completed", {"threadId": tid, "item": {"id": reasoning_id, "type": "reasoning", "summary": ["Reviewing the mobile layout and identifying the next change."]}})
                add_event(repo, "item/started", {"threadId": tid, "item": {"id": turn_id + "-msg", "type": "agentMessage"}})
                add_event(repo, "item/agentMessage/delta", {"threadId": tid, "itemId": turn_id + "-msg", "delta": response})
                add_event(repo, "item/completed", {"threadId": tid, "item": agent_item(response) | {"id": turn_id + "-msg"}})
                add_event(repo, "turn/completed", {"threadId": tid, "turn": {"id": turn_id, "status": "completed", "items": items}})
            threading.Thread(target=finish_demo_turn, daemon=True).start()
            self.send_json(200, {"turn": {"id": turn_id, "status": "inProgress"}, "sessionId": tid, "sessions": sessions(repo)})
            return
        if path == "/api/codex/goal":
            action = data.get("action")
            if action in ("pause", "clear"):
                if action == "clear":
                    GOALS[repo] = None
                elif GOALS[repo]:
                    GOALS[repo]["status"] = "paused"
                self.send_json(200, {"goal": GOALS[repo], "paused": bool(GOALS[repo] and GOALS[repo]["status"] == "paused"), "cleared": action == "clear"})
                return
            objective = str(data.get("objective", "")).strip()
            if objective:
                GOALS[repo] = {"objective": objective, "status": "active"}
            self.send_json(200, {"goal": GOALS[repo]})
            return
        if path == "/api/preview":
            action = data.get("action", "preview-status")
            if action == "preview-stop":
                PREVIEWS[repo] = False
            elif action == "preview-start":
                PREVIEWS[repo] = True
            self.send_json(200, {"running": PREVIEWS[repo], "url": REPO_BY_ID[repo]["viewer"]})
            return
        if path == "/api/git":
            action = data.get("action", "status")
            files = [
                {"status": " M", "path": "src/App.tsx" if repo == "do_milion" else "frontend/src/App.jsx"},
                {"status": " M", "path": "src/styles.css" if repo == "do_milion" else "frontend/src/styles.css"},
            ]
            if action == "status":
                self.send_json(200, {"branch": "main", "status": "## main\n M sample UI changes", "remote": REPO_BY_ID[repo]["remote"], "files": files})
            elif action == "diff":
                self.send_json(200, {"stat": "2 files changed, 12 insertions(+), 4 deletions(-) [sample]", "diff": "+ sample style update\n- previous sample style"})
            elif action == "stage":
                self.send_json(200, {"staged": data.get("paths", []), "status": "## main\nM  sample UI changes"})
            elif action == "commit":
                self.send_json(200, {"commit": "[simulated] Sample commit; no Git data changed."})
            elif action == "push":
                self.send_json(200, {"push": "[simulated] No network push was made."})
            elif action == "public-key":
                self.send_json(200, {"publicKey": "LOCAL DEMO — no deploy key", "remote": REPO_BY_ID[repo]["remote"]})
            else:
                self.send_json(400, {"error": "Unsupported sample Git action."})
            return
        if path in ("/api/codex/upload", "/api/codex/attachment-delete"):
            self.send_json(200, {"file": {"name": data.get("name", "sample.txt"), "path": "local demo sample attachment", "size": 123, "mimeType": "text/plain"}, "deleted": True})
            return
        if path == "/api/approve":
            self.send_json(200, {"ok": True})
            return
        self.send_json(404, {"error": "Not found in local demo."})

    def session_token(self) -> str | None:
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
            return cookie["dp_session"].value
        except Exception:
            return None

SESSIONS_AUTH: dict[str, dict] = {}

if __name__ == "__main__":
    print(f"Cerato Dev Portal local demo: http://{HOST}:{PORT}", flush=True)
    print(f"Sample portal password: {DEMO_PASSWORD}", flush=True)
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
