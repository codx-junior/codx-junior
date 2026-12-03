# dev/ — a codx-junior dev instance on the shared checkout

One container that runs **this** checkout, live:

* `api/`, `scripts/`, `set_env.sh`, `.codx` come from the shared folder (bind
  mount), so external processes and the instance see the same files;
* the UI is the **Vite dev server** (HMR) — edit `client/src/**` and the browser
  updates, no rebuild, no restart;
* the API is **not** watched (`uvicorn --reload` is off on purpose). A Python
  change is applied by restarting it: `dev/restart-api.sh`.

Everything else (settings, analytics, logs, uploads) lives on the host, next to
the checkout, so nothing hides inside a container layer.

## Run it

From the repository root:

```bash
./dev-install-shared.sh --provider deepseek --key sk-xxxxxxxx
# then open http://127.0.0.1:19981
```

First run builds `codxjuniorai/codx-junior:dev` (pulls the base image, runs
`npm ci`: several minutes). Later runs reuse it; `--build` forces a rebuild, e.g.
after changing `package.json`.

Common options:

```bash
./dev-install-shared.sh --coworking            # + /var/run/docker.sock (workspaces, browser/computer)
./dev-install-shared.sh --projects /srv/work   # projects tree (default /home/shared)
./dev-install-shared.sh --home /srv/cj-dev     # instance state (default <checkout>/../codx-junior-dev)
./dev-install-shared.sh --status               # stack + supervisor programs
./dev-install-shared.sh --logs                 # follow the container logs
./dev-install-shared.sh --down                 # stop, keep state
./dev-install-shared.sh --purge --yes          # stop and delete the state
```

## DIND: the same checkout behind Traefik

For a dev instance that keeps the domain/TLS deployment, use the main installer
in DIND mode. The checkout is mounted into the nested stack, so the UI and API
still run from the working tree:

```bash
./install.sh --mode dind --dev --traefik slave --domain dev.example.com \
    --proxy-network docker_default --instance codx-dev
```

* the wrapper mounts the checkout at `/data/dev/source`;
* its first start builds `codxjuniorai/codx-junior:dev` inside the nested daemon
  (several minutes, ~12 GB in the instance storage; rerun with `--build` after
  dependency changes);
* the inner installer mounts the source into the app, serves the UI with Vite and
  keeps the nested Traefik routing — nothing is published on the host;
* the API is restarted inside the nested stack:

```bash
docker exec codx-dev docker exec codx-junior supervisorctl restart api
```

The host delegation is the same code: `./install.sh --mode local --dev` runs this
installer, and `--dev` together with a proxy falls back to the legacy host
overlay.

## Migrating an instance to the 1000:1000 identity

The stack runs as **one** identity: `CODX_UID`/`CODX_GID` when you pin them,
otherwise `1000:1000` (`scripts/identity.sh`). An instance created before that
change keeps running as **root**, and re-creating the container does not change
it: `codx-junior-installer/demo/Dockerfile.dev` COPYs the entrypoint at **build**
time, so the container re-runs whatever script was baked into the image months
ago. `docker restart` and `compose down && up` keep the old one — that is why
the instance looks healthy and is still root.

One command migrates a whole instance: it stops the stack, hands the state, the
projects tree and the **mounted checkout** to the identity (the API writes
`.codx` there, Vite writes `client/node_modules/.vite`), rebuilds the image and
recreates the container.

```bash
./dev-install-shared.sh --rebuild-all        # this stack (dev/docker-compose.dev-shared.yaml)
./dev-install.sh --rebuild-all               # the codx-junior-installer/demo stack
```

It ends with `Identity ok: supervisord runs as 1000:1000`, or it stops with the
reason. Re-running the normal installer does the image half by itself: an image
whose baked entrypoint predates the identity is rebuilt instead of reused.
`./install.sh --mode local --dev` delegates to this installer, so it inherits
the same behaviour.

Check any instance at any time:

```bash
./dev-install-shared.sh --status              # expected identity vs running uid
docker top codx-junior-dev -o user,comm       # supervisord must NOT be root
docker logs codx-junior-dev 2>&1 | grep -E 'Identity:|Dev source:|Dropping to'
```

The first start after the migration re-owns the image caches (`~/.cache`,
`~/.local`) that the root era filled, so it takes minutes. Every later start
costs one `stat()` per path.

For a **DIND dev** instance (`install.sh --mode dind --dev`) the same rule
applies one level down, and there the dev image belongs to the **nested**
daemon, not to your host one. `dind/entrypoint.sh` compares the entrypoint baked
in `codxjuniorai/codx-junior:dev` with `codx-junior-installer/demo/entrypoint.sh`
from the mounted checkout and rebuilds when they differ, so a plain re-run is
enough and a root-era image can never be reused:

```bash
./install.sh --mode dind --dev --traefik slave --domain dev.example.com \
    --proxy-network docker_default --instance codx-dev
bash scripts/fix_permissions.sh --apply <instance-data>/dev/source \
    <instance-data>/projects <instance-data>/settings
```

`CODX_DEV_REBUILD=1` (or `--build`) still forces that build, and the wrapper
logs its decision — look for `dev: rebuilding …` / `dev: reusing …` in
`docker logs <instance>`.

## The daily loop

```bash
# UI: nothing to do. Save the file, the browser updates through Vite HMR.
# API: restart only uvicorn (Vite and the HMR socket stay up):
./dev/restart-api.sh                # endpoints, services, models
./dev/restart-api.sh all            # + background worker (tools, harness, orchestration)
./dev/restart-api.sh all --delay 60 # restart after the current turn ends
```

`dev/restart-api.sh` is `supervisorctl restart api` inside the container. A
`docker restart` would also kill Vite and force a cold start — avoid it.

Inside the container the programs are `api`, `api-background` and `web` (Vite):

```bash
docker exec -it codx-junior-dev supervisorctl status
```

### Dev mode menu

On a dev instance the main menu has a **Dev mode** submenu with all the reload
actions (admins only; it only appears when the API runs with
`CODX_JUNIOR_DEV=1`). It is rendered in the sidebar footer menu — the user chip
at the bottom left, above **Settings** — and in the avatar menu:

| Entry | What it does |
|---|---|
| **Reload client (Vite)** | restarts the client server; the page reloads when Vite answers again |
| **Reload API** | restarts uvicorn; the API answers `202` first, then the page reloads when `/api/health` answers |
| **Reload background worker** | restarts the orchestration worker |
| **Reload all + pull latest** | `git pull --ff-only` on the current branch, then restarts client, worker and API |

The submenu shows the current branch/commit and how many files are dirty. The
individual reloads apply the working tree as it is; only **Reload all** pulls
from the branch first (never a merge or a force, so local changes are kept and
a conflicting pull is reported as a warning).

Backend: `GET /api/dev/info` and `POST /api/dev/reload` (admin-only, see
`api/codx/junior/api/dev.py`). The pull runs inside the container as root, so
git metadata in the shared checkout is updated as root, like any other
container write.

## The mount map

| Host | Container | What |
|---|---|---|
| `<checkout>` | `/home/codx-junior/codx-junior` | source, scripts, `.codx` (live) |
| `/home/shared` (`--projects`) | `/home/codx-junior-projects` | projects |
| `<home>/settings` | `/home/codx-junior/.codx-junior` | users, profiles, global settings, workspaces |
| `<home>/analytics` | `/home/codx-junior/analytics` | analytics + AI raw logs (`chats/`) |
| `<home>/api-logs` | `/home/codx-junior/api-logs` | per-request JSONL |
| `<home>/calendar` | `/home/codx-junior/calendar` | global agenda |
| `<home>/companies` | `/home/codx-junior/companies` | company OS data |
| `<home>/static` | `/home/codx-junior/static` | uploads / images |
| `<home>/logs/supervisor` | `/var/log/codx-junior-supervisor` | `api.log`, `api-background.log`, `web.log`, `supervisord.log` |
| `<home>/logs/api` | `/var/log/codx-junior-api` | application log files |
| `dev/supervisord.dev-shared.conf` | `/etc/supervisord.conf` | supervisor programs (reload pinned off) |

Not mapped on purpose:

* `/home/codx-junior/.venv` and `/home/codx-junior/node_modules` — baked in the
  image, one level **above** the mount, so the bind mount cannot hide them;
* `/tmp/codx-junior-runtime` — locks and worker heartbeats. It is per
  installation: sharing it with another instance (e.g. a DIND one on the same
  projects tree) makes both report a dead worker.

## Why the API does not auto-reload

The checkout is written by other processes. `uvicorn --reload` restarts the API
on every Python write: during an agent turn that kills the turn, and while
somebody edits it makes the API flap. `scripts/run_api.sh` documents the same
rule. So the API reads the mounted code at process start, and restarts when you
say so.

The stock dev image pins `CODX_JUNIOR_API_RELOAD="1"` in its supervisor config,
which is why this stack mounts its own `dev/supervisord.dev-shared.conf`
(`"0"`); an environment variable alone would be overridden.

## Shared-folder notes

* **File watching.** Vite uses inotify. A local filesystem (ext4/xfs/btrfs) is
  fine. On virtiofs/9p/SMB/NFS the events may not arrive: then add polling to
  `client/vite.config.ts`
  (`watch: { ignored: ['**/.codx/**'], usePolling: true, interval: 300 }`).
  `.codx` is ignored already because the control plane writes there constantly.
* **Ownership.** The container runs as the stack identity (`CODX_UID`/
  `CODX_GID`, else 1000:1000) and the entrypoint claims every path it writes: the
  state folders, the projects tree and — because it is a bind mount — the shared
  checkout itself (`.codx` indexes, Vite's `client/node_modules/.vite`). Files it
  creates there belong to that identity, not to root, so a host writer must use
  the same uid or `chown` what it owns; `--rebuild-all` migrates a tree that
  another user left behind. Python bytecode is redirected to
  `/home/codx-junior/.pycache`, outside the mount.
* **Python dependencies** come from the image venv. After a `pyproject.toml`
  change: `--sync-deps` (pip into the running container, lost on recreate) or
  rebuild the dev image. Node dependencies live in the shared
  `client/node_modules`, so `npm install` from the VM is enough.
* **Same projects tree as the DIND instance**: both instances write project
  `.codx` state; that is what "shared" implies. Point `--projects` at a scratch
  folder if you only want UI work.
* **The checkout is also a project** in that tree, and it is the code this
  instance runs. If you let the instance's own agents work on it, they are
  editing the running app: with the API restart being explicit that is
  survivable, but a broken `api/` still breaks the next restart.
