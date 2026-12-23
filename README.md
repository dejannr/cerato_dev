# Cerato Dev Portal

Private PWA for a standalone Codex workspace and URL-based application previews.

## Product model

Codex threads are global. A user can describe the target application or server path in a prompt; no repository is selected as the session owner. The production app starts one app-server bridge using the configured shared Codex account. New threads use `/opt/dev` as their stable starting directory, with the existing unrestricted server permissions. Thread history remains in Codex app-server; portal metadata stores the thread ID, title, active thread, model, reasoning choice, and timestamps in the protected server state file.

`repos.json` remains available to server helpers and existing runtime configuration. It is not a session router or required chat context. Existing thread metadata is merged into one global list when the portal starts. Keep Codex credentials, portal password hashes, session keys, uploads, and runtime state outside this repository.

## Preview

Codex starts applications when requested. The Preview screen only accepts a URL and displays it; it never starts or stops a process. Public HTTPS URLs load directly. Desktop mode uses a fixed 1440 × 900 CSS viewport and Mobile mode uses 390 × 844 CSS pixels, scaled to fit the screen. The current URL can be opened in a new browser tab.

For services listening on the droplet loopback, use a URL such as `http://127.0.0.1:3000`. The portal proxies these requests through `/_local_preview/<port>/`, restricted to loopback ports 1024–65535 and authenticated portal sessions. The proxy rewrites common root-relative HTML, CSS, and JavaScript asset paths. WebSocket upgrades are not handled by the Python portal proxy, so development-server HMR may not work through it; use a public HTTPS preview endpoint for HMR or open the page directly where appropriate. Remote sites can refuse iframe embedding through their CSP or `X-Frame-Options`; the direct open action remains available.

The service worker caches only the portal shell. API responses and preview content are excluded from the cache.
The last preview URL and recent preview URLs are shared between devices in a separate protected server state file; the local demo keeps the same fields in its private demo state.

## Server deployment files

The live portal is served at `https://dev.ceratosystems.com`. Its service unit is `deploy/dev-portal.service`; the Nginx template is `deploy/nginx.dev.ceratosystems.com`. The Codex worker accounts use `deploy/codex-unrestricted.sudoers` for full server access when requested.

Useful service commands:

- `systemctl status dev-portal.service`
- `journalctl -u dev-portal.service`
- `nginx -t && systemctl reload nginx` after proxy changes

## Local styling demo

The local demo uses the same UI and simulates Codex, sessions, reasoning, goals, usage limits, attachments, and preview content. It does not contact Codex, Git, SSH, a droplet, or any URL entered in Preview. A sample URL produces a local sample page that identifies the entered host but does not fetch it.

Run it with Python 3:

```sh
python3 local_demo.py
```

Open `http://127.0.0.1:8040` and sign in with `Devdev123$`. The server binds to localhost only. Demo session metadata and sample conversation history persist at `~/.cerato-dev-demo/state.json`, outside this repository. To reset sample data, stop the demo and remove that file.
