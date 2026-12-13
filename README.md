# Cerato Dev Portal

Private browser portal for the repositories configured in `repos.json`.

## Access

The portal is served at `https://dev.ceratosystems.com`. The first portal password is initialized as a scrypt hash in `/var/lib/devportal/password.hash`; change it with **Change password** in the portal. The hash is not stored in this repository.

Codex CLI `0.165.0` exposes the app-server protocol used here. Its generated protocol schema includes `account/login/start` with `chatgptDeviceCode`, `account/read`, `model/list`, `thread/goal/get`, and `thread/goal/set`. The portal uses these supported methods for device login, `/status`, model choices, and `/goal`. The account is not connected until you complete the device flow in Dev mode; sign in separately for each repository worker. Each repository has a separate Linux worker and Codex home so its agent cannot access the other configured repository. Codex threads are stored by the app-server in that worker's home, with portal thread IDs kept in `/var/lib/devportal/state.json`. Available model choices appear after account sign-in.

## Repositories

`repos.json` is the allowlist. It maps a stable repository ID to its absolute workspace, dedicated worker account, optional viewer URL, and optional isolated preview configuration. Never accept workspace paths from browser requests.

The configured workspaces are clean clones of their GitHub `main` branches under `/srv/devportal/workspaces/`. The existing server checkouts were left untouched. To add a repository, create a dedicated non-login worker account, clone the repository into a private workspace owned by that account, add the account to `devportal-workers`, then add its entry to `repos.json`. A basic viewer URL can be added there; a new preview stack also needs a preview runner and authenticated Nginx proxy locations. Both initial repositories now have isolated previews: `do_milion` uses an external runtime overlay, private Node 24.24.0 runtime, and separate PostgreSQL preview and shadow databases; `cerato_lux` uses its own Vite/FastAPI processes, SQLite database, and uploads directory. Its Vite runtime config is stored under `/var/lib/devportal-lux`; preview startup does not write config files or exclude rules into the clone. Preview source and runtime data stay outside Git history. The Do Milion preview database is isolated from the repository and contains pilot content: one published daily set with eight challenges and 80 puzzle tiles. The repository’s documented `npm run db:seed` command currently fails because the seed script does not persist the challenges before publishing; the preview was seeded with a runtime-only patch outside the clone. The clone remains unchanged. A source-sync process mirrors workspace edits to the separate Next.js runtime overlay so the preview reflects Codex changes while keeping generated runtime configuration and dependencies out of Git.

## Service operations

- `systemctl status dev-portal.service`
- `journalctl -u dev-portal.service`
- `nginx -t && systemctl reload nginx` after proxy changes
- Previews bind to loopback only and are reached through authenticated paths under `/preview/` and `/preview-api/`.
- Certbot renews the TLS certificate on its scheduled timer.

The portal's Python source, UI, Git helper, Nginx template, systemd unit, and sudoers template are in this Git repository (`app.py`, `index.html`, `bin/`, and `deploy/`). The deployed tree and repository allowlist are root-owned and read-only to the portal service user. The sudoers helper is installed as a separate root-owned executable at `/usr/local/libexec/devportal-git-helper`, not a link into the editable source tree. Runtime state, password hash, Codex credentials, repository checkouts, preview environment secrets, preview databases, Node runtime binaries, and uploaded preview files are stored outside it.

## Git push

Each clone uses its repository-specific SSH deploy key and strict GitHub host-key checking. In Dev mode, use **Show GitHub deploy key** for each repository and add that public key in the matching GitHub repository under Settings → Deploy keys with write access. The private key stays in that repository worker’s protected home. Git status lists changed paths; select only the intended files to stage, inspect the combined staged and unstaged diff, enter a one-line commit message, and then commit. Credential and environment file contents are excluded from browser diffs and cannot be staged through the portal. Push remains unavailable until both deploy keys are added with write access.
