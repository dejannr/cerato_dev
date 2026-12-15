# Cerato Dev Portal

Private browser portal for working with configured repositories on the Cerato development server.

## Production service

The live portal is served at `https://dev.ceratosystems.com`. Its password hash and session key live under `/var/lib/devportal` and are never stored in this repository. Repository workspaces, Codex credentials, preview databases, uploads, and preview runtime files also live outside this source tree.

`repos.json` maps each repository ID to its workspace, worker account, preview, and database context. The portal uses the selected repository as Codex’s default working directory. The active Codex session, model, and reasoning choice are stored on the server and restored when the session is reopened.

The `devportal-workers` group contains the configured Codex worker accounts. `deploy/codex-unrestricted.sudoers` grants those workers passwordless sudo for any command, so Codex can administer the server when requested. The app server still starts under the selected repository worker and uses that worker’s Codex home.

## Repository previews

The repository workspace and each running preview are separate. Preview paths and runtime configuration are listed in `repos.json`. Preview environment files and database credentials are stored outside the repository. The configured previews use isolated PostgreSQL databases and private upload directories.

The portal’s application, UI, Git helpers, deployment templates, and repository metadata are versioned here. Never add server credentials, `.env` files, session keys, logs, uploads, or runtime databases to Git.

## Service operations

- `systemctl status dev-portal.service`
- `journalctl -u dev-portal.service`
- `nginx -t && systemctl reload nginx` after proxy changes

The portal service is managed by `deploy/dev-portal.service`. Its Nginx site template is in `deploy/nginx.dev.ceratosystems.com`.

## Run a local styling demo

The local demo runs the same `index.html` UI with sample repositories, conversations, usage limits, Git status, and application previews. Codex requests and Git actions are simulated and make no changes outside the demo process. It needs only Python 3.

```sh
python3 local_demo.py
```

Open `http://127.0.0.1:8040` and sign in with the sample password `Devdev123$`. The server binds to localhost only.
