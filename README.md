# Cerato Dev Portal

Private browser portal for the repositories configured in `repos.json`.

## Access

The portal is served at `https://dev.ceratosystems.com`. The first portal password is initialized as a scrypt hash in `/var/lib/devportal/password.hash`; change it with **Change password** in the portal. The hash is not stored in this repository.

Codex signs in through the installed Codex app-server device flow. Each repository has a separate Linux worker and Codex home so its agent cannot access the other configured repository. Connect Codex from Dev mode for each repository. Codex threads are stored by the app-server in that worker's home, with portal thread IDs kept in `/var/lib/devportal/state.json`.

## Repositories

`repos.json` is the allowlist. It maps a stable repository ID to its absolute workspace, dedicated worker account, optional viewer URL, and optional isolated preview configuration. Never accept workspace paths from browser requests.

The configured workspaces are clean clones of their GitHub `main` branches under `/srv/devportal/workspaces/`. The existing server checkouts were left untouched. To add a repository, create a dedicated non-login worker account, clone the repository into a private workspace owned by that account, add the account to `devportal-workers`, then add its entry to `repos.json`. A basic viewer URL can be added there; a new preview stack also needs a preview runner and authenticated Nginx proxy locations. Both initial repositories now have isolated previews: `do_milion` uses an external runtime overlay, private Node 24.24.0 runtime, and separate PostgreSQL preview and shadow databases; `cerato_lux` uses its own Vite/FastAPI processes, SQLite database, and uploads directory. Preview source and runtime data stay outside Git history. The Do Milion page is running and reachable, but its current preview database has no published daily quiz: the repository’s documented `npm run db:seed` command fails with “Demo set must contain eight challenges before publishing.” I left the repository source unchanged.

## Service operations

- `systemctl status dev-portal.service`
- `journalctl -u dev-portal.service`
- `nginx -t && systemctl reload nginx` after proxy changes
- Previews bind to loopback only and are reached through authenticated paths under `/preview/` and `/preview-api/`.
- Certbot renews the TLS certificate on its scheduled timer.

The portal's Python source, UI, Git helper, Nginx template, systemd unit, and sudoers template are in this Git repository (`app.py`, `index.html`, `bin/`, and `deploy/`). Runtime state, password hash, Codex credentials, repository checkouts, preview environment secrets, preview databases, Node runtime binaries, and uploaded preview files are stored outside it.

## Git push

Each clone uses its repository-specific SSH deploy key and strict GitHub host-key checking. In Dev mode, use **Show GitHub deploy key** for each repository and add that public key in the matching GitHub repository under Settings → Deploy keys with write access. The private key stays in that repository worker’s protected home. Push remains unavailable until both keys are added.
