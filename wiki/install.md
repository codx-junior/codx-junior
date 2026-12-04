---
title: Install and update codx-junior
description: The unified installer — install, upgrade, keep your answers and operate an instance.
---

# Install and update codx-junior

codx-junior runs as **one application container**: FastAPI, the background
worker and nginx (the compiled SPA). Knowledge is embedded LanceDB, so there is
no vector database and no model server to run.

You install it with `install.sh` and you upgrade it with **the same script**.
Everything the installer creates stays inside the installation folder you
choose — `--home`, `/opt/codx-junior` by default.

## Get the installer

Two ways, both running the same installer:

```bash
# a) no checkout — download, review, then run (the form to use on a server)
curl -fsSL -o install.sh https://raw.githubusercontent.com/codx-junior/codx-junior/main/install.sh
less install.sh
sudo bash install.sh --provider deepseek --key sk-xxxxxxxx

# b) from a checkout — offline, or to read the code first
git clone https://github.com/codx-junior/codx-junior
cd codx-junior
sudo ./install.sh --provider deepseek --key sk-xxxxxxxx
```

::: tip Why not one line?
Piping the download straight into a shell also works, but on a server it means
running an installer you have never read, as root. The three lines above run the
same installer to the same result, and they leave you with the script itself for
the next run: `bash install.sh --home /opt/codx-junior update`.
:::

Both end with the same installation:

| | (a) download, then run | (b) checkout |
| --- | --- | --- |
| source used | a git checkout in `<home>/src` | your checkout |
| runtime copy | `<home>/lib` | `<home>/lib` |
| upgrade refreshes | `<home>/src`, then `<home>/lib` | `<home>/lib` from your checkout |

`<home>/lib` is not a detail: the generated CLI runs **that copy** of the
installer. See [Update an instance](#update-an-instance).

## Requirements

| | |
| --- | --- |
| Host | Linux with Docker 20.10+ and the Compose v2 plugin |
| Minimum | 2 vCPU / 4 GB RAM / 40 GB disk |
| Recommended | 4 vCPU / 8 GB RAM |
| Image | ~8–12 GB, complete (document/OCR tools, Playwright, local embeddings) |
| Model | one API key for an OpenAI-compatible provider |

## Install recipes

| You want… | Command |
| --- | --- |
| try it locally | `./install.sh --mode local --provider deepseek --key sk-…` |
| public server + HTTPS | `sudo ./install.sh --mode server --domain codx.example.com --acme-email ops@example.com --provider deepseek --key sk-…` |
| behind an existing proxy | `sudo ./install.sh --mode server --traefik slave --domain codx.example.com --proxy-network traefik --provider deepseek --key sk-…` |
| several instances on one host | `sudo ./install.sh --mode dind --traefik primary --instance team-a --provider deepseek --key sk-…` |
| a live development instance | `./dev-install-shared.sh --provider deepseek --key sk-…` |

Only `--provider` and `--key` are required. Run the installer with no arguments
on a terminal and it walks you through every setting, offering the current value
as the default.

### Local-only

```bash
./install.sh --mode local --provider deepseek --key sk-xxxxxxxx
# -> http://localhost:19981
```

The UI is bound to `127.0.0.1` only. This is the recommended first run: no DNS,
no TLS, no public exposure.

### Public server with HTTPS

```bash
sudo ./install.sh --mode server --domain codx.example.com \
  --acme-email ops@example.com --provider deepseek --key sk-xxxxxxxx
# -> https://codx.example.com
```

Create the DNS `A` record first. The installer starts the bundled Traefik and
waits for the certificate.

### Several instances on one host — DIND

`--mode dind` puts the whole stack inside a Docker-in-Docker wrapper, so each
instance has its own daemon, network and image layers while the host ports are
shared. Note that the **in-app updater is disabled for DIND** by design (see
[In-app update](#in-app-update)); upgrade from the host.

### Development instance

```bash
./dev-install-shared.sh --provider deepseek --key sk-xxxxxxxx
# -> http://localhost:19981
```

It builds `codxjuniorai/codx-junior:dev` from the current checkout, mounts that
checkout into the container and runs the Vite dev server, so UI changes appear
without a rebuild. State lives in `<checkout>/../codx-junior-dev`, **outside**
the repository, together with the `tmp/` and cache folders the container uses.
The demo variant of the same stack is `./dev-install.sh`.

::: tip Driving dev actions through the installer
`sudo ./install.sh --dev …` hands over to `dev-install-shared.sh`, forwarding
`--provider`, `--key`, `--port`, `--projects`, `--coworking`, `--build` and
`--rebuild-all`.
:::

## First boot

1. Open the URL.
2. Sign in as `admin` and **set a strong password immediately**.
3. Finish the setup: workspace, project and model.
4. Add a repository: a Git URL or a folder on the server.
5. Open **AI Models**, add the provider and pick the default model.

::: warning Exposing the instance
Complete the admin password and setup **before** making the port reachable from
the internet. On a shared or public host, a one-time setup token or a
pre-provisioned admin is the safe pattern.
:::

## Options you are likely to need

```bash
--home PATH             installation root                [/opt/codx-junior]
--instance NAME         instance slug (containers, volumes, router names)
--mode local|server|dind
--port 8080             publish on another port
--projects /srv/repos   where your projects live
--provider / --key      provider and API key (or --key-file, --no-ai)
--features core|all|id,…
--coworking             mount the Docker socket (browser/desktop sessions)
--build                 build the image from source instead of pulling it
--dev                   development instance
--dry-run               show what would run, change nothing
--non-interactive       accept every saved answer, ask nothing
```

Full reference: the
[installer README](https://github.com/codx-junior/codx-junior/blob/main/codx-junior-installer/README.md).

## Re-running uses your saved answers

You never answer the wizard twice. Before it builds or pulls anything the
installer writes the resolved selections to:

```text
<home>/installation.env          # mode 600, may hold the provider key
```

The next run reads them back as the defaults:

| How the installer is started | Answers are read from |
| --- | --- |
| `<home>/bin/codx-junior update` | `<home>/installation.env` (the CLI exports it) |
| `install.sh --home X …` | `X/installation.env` |
| `install.sh` run inside the home | `./installation.env` |
| `CODX_JUNIOR_INSTALLER_STATE=/path/file` | that file — an explicit override always wins |

Precedence is: **CLI flags → `<home>/config/<instance>.env` → `installation.env`
→ built-in defaults**. So a bare re-run, or `--non-interactive`, asks only for
what none of those files know. Delete `installation.env` to start from clean
defaults.

::: tip Coming back to an instance from anywhere
`cd` into the installation folder and run the CLI, or point any fresh installer
at it with `--home`. The setup assistant inside the UI and the installer share
the same answers, so the instance you configured is the instance you upgrade.
:::

## Update an instance

Pick the row that matches how the instance was installed. `--home` is only
required when you are **not** inside the installation folder.

| Instance | Update command |
| --- | --- |
| one-line install | `sudo /opt/codx-junior/bin/codx-junior update` |
| one-line install, want the newest **installer** too | `curl -fsSLO https://raw.githubusercontent.com/codx-junior/codx-junior/main/install.sh && sudo bash install.sh --home /opt/codx-junior update` |
| installed from a checkout | `cd <checkout> && git pull && sudo ./install.sh --home /opt/codx-junior update` |
| any layout, pinned image | add `--image codxjuniorai/codx-junior:v1.2.3` |
| DIND instance | same command with `--mode dind` and the same `--home` |
| host dev stack | `./dev-install-shared.sh --rebuild-all` |
| demo dev stack | `./dev-install.sh --rebuild-all` |
| dev through the installer | `sudo ./install.sh --dev --rebuild-all` |
| from the UI | **Settings → Updates** (not for DIND) |

`update` is the only refresh command; `--update` is the same thing as a flag.
`--upgrade` does **not** exist and is rejected:

```text
ERROR: unknown option or command: --upgrade (see --help)
```

### What an upgrade actually refreshes

An upgrade has to move two independent things, and knowing which one you are
moving explains most surprises:

| Part | Refreshed by | Notes |
| --- | --- | --- |
| application image | every `update` | newest published tag, unless `--image`, `--build` or `--no-pull` |
| `<home>/lib` (installer code) | a **fresh** `install.sh` run with `--home` | the CLI runs this copy, it does not fetch it |
| `<home>/src` (git checkout) | a fresh one-line install in `update` mode | `git fetch` + `reset --hard FETCH_HEAD` |
| projects, settings, data | never | they live outside the checkout, so a reset cannot touch them |

That is why the row "want the newest installer too" exists: a new flag, a new
migration step or a fix in the install logic only reaches `<home>/lib` when a
current `install.sh` runs. Running a current installer is also the way to leave
a **stale `lib/`** behind — paste the one-line command, add `--home`.

### In-app update

Admins can upgrade from the UI (**Settings → Updates**): it pulls the image and runs `codx-junior update`
from a helper container. The installer publishes `<home>/data/settings/installer.json`
for this, and instances created before it are found through their compose labels.

For a **DIND** instance the panel deliberately refuses and shows the host command
instead — the nested daemon has to recreate its own wrapper, which a helper
container cannot do. That refusal is the documented behaviour, not a failure:

```bash
cd /opt/codx-junior
sudo ./bin/codx-junior status    # read-only: what is running
sudo ./bin/codx-junior update    # then update
```

`docker restart <instance>` also applies a new app image (the wrapper entrypoint
pulls it, and rebuilds a dev image whose baked entrypoint is stale), but it does
**not** refresh `<home>/lib` — so the installer command above is the complete
upgrade, and the restart alone is the fallback when `lib/` is already current.

### Upgrading a development instance

A dev instance runs the image entrypoint that was **baked at build time**, so
recreating the container is not enough after the entrypoint changes (for example
the 1000:1000 identity migration) — the dev image has to be rebuilt. One command
does the whole dance:

```bash
./dev-install-shared.sh --rebuild-all
```

It stops the stack, hands the state, the projects tree and the mounted checkout
to the stack identity, rebuilds the dev image and recreates the container. A
plain re-run also rebuilds **only when the baked entrypoint differs** from the
checkout, so the rebuild is automatic but never repeated for nothing.

Other dev actions:

```bash
./dev-install-shared.sh --status            # stack + supervisor programs
./dev-install-shared.sh --logs              # follow api / web logs
./dev-install-shared.sh --down              # stop, keep the state
./dev-install-shared.sh --purge             # stop and delete the state
./dev-install-shared.sh --clean-scratch     # move tmp/, .tmp/, caches out of the repo
./dev-install-shared.sh --sync-deps         # pip install -e api after a pyproject change
```

::: warning Run the installer on the host
The Docker daemon resolves bind mounts, so a dev or DIND install must be started
from the **host**, not from inside the container. The installer refuses
`--rebuild-all` when the running container mounts a different path than the
checkout you invoked it from.
:::

## Operate

```bash
<home>/bin/codx-junior status       # state, ports, URL
<home>/bin/codx-junior logs         # follow the container log
<home>/bin/codx-junior update       # newest image, recreate
<home>/bin/codx-junior restart      # restart in place
<home>/bin/codx-junior down | up    # stop / start
<home>/bin/codx-junior doctor       # diagnostics
<home>/bin/codx-junior config       # resolved compose configuration
<home>/bin/codx-junior url          # the URL to open
```

The CLI is named `codx-junior` for the default instance and
`codx-junior-<instance>` otherwise; add `<home>/bin` to `PATH` for the short
name. The same commands work as installer arguments:
`sudo ./install.sh --home /opt/codx-junior status|logs|down|up|restart|update|doctor|config|url|env|version`.

### Remove an installation

The default keeps projects, data and images:

```bash
sudo ./install.sh remove                       # assistant + summary + confirmation
sudo ./install.sh remove --delete-files        # also .env, compose, installation.env, lib/, bin/
sudo ./install.sh remove --delete-files --confirm-delete   # automation
sudo ./install.sh remove --delete-files --dry-run          # preview only
```

Removal is irreversible and lists every file it will delete — or prints exactly
`No files will be removed`. External Traefik networks are never removed.

## Where things live

| | |
| --- | --- |
| Installer home | `<home>` (`/opt/codx-junior`): `installation.env`, `.env`, `docker-compose.yaml`, `bin/`, `lib/`, `src/`, `data/`, `install.log` |
| Projects | the host folder you chose (`--projects`, default `<home>/projects`) |
| Settings | `<home>/data` — mounted at `/home/codx-junior/.codx-junior` |
| Analytics / logs | `<home>/data/analytics` |
| Knowledge | embedded LanceDB inside the settings folder |

Nothing is written to `/usr/local/bin` or `/etc/systemd/system`. Every service
carries `restart: unless-stopped`, so there is no systemd unit and upgrades run
no `systemctl`. Copies that older installer versions left outside `<home>` are
removed automatically.

## Ownership: the 1000:1000 identity

Images released after the identity migration run as **uid/gid 1000:1000**
(`codx-junior`) and the entrypoint claims the folders it mounts. An instance
created before that change keeps running as `root` until its image is rebuilt,
because the old entrypoint is baked into it.

```bash
# check what the container really runs as
docker top <instance>

# one command migrates a dev instance: stop, fix ownership, rebuild, recreate
./dev-install-shared.sh --rebuild-all
```

`--rebuild-all` hands the state, the projects tree and the mounted checkout to
`CODX_UID`/`CODX_GID` (default `1000:1000`) and rebuilds the image, so the new
entrypoint is baked in. To migrate a plain (non-dev) installation, run a current
installer with `update`; `scripts/fix_permissions.sh` reports and, with
`--apply`, moves ownership of an existing tree.

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| `--upgrade` not recognised | `--upgrade` does not exist; use `update` or `--update` |
| `--rebuild-all` rejected | it is a dev action: add `--dev` (host) or `--mode dind --dev` |
| "no settings file at …" | pass `--home` (or run from inside the installation folder) |
| changes to the installer have no effect | you are running `<home>/lib/install.sh`; run a current `install.sh --home … update` |
| HTTPS never becomes ready | the DNS `A` record must point at the host and port 80 must be reachable; check `docker logs -f <instance>-traefik` |
| port 80/443 already in use | stop the other proxy, or use `--traefik slave` |
| UI opens, API disconnected | `<home>/bin/codx-junior logs`; check the `api` / `api-background` programs |
| `pull access denied` | publish the image to `codxjuniorai/codx-junior`, or use `--build` |
| dev stack keeps an old entrypoint | `./dev-install-shared.sh --rebuild-all` |
| files owned by `root` in the checkout | `./dev-install-shared.sh --rebuild-all`, or `scripts/fix_permissions.sh --apply` |
| knowledge search is lexical only | configure an embeddings model |

```bash
# health
curl -fsS http://localhost:19981/api/health

# logs
<home>/bin/codx-junior logs
docker logs -f <instance>

# stop / start
docker compose -p <instance> down
docker compose -p <instance> up -d
```

More: [Setup and operations](/setup-and-installation) and
[Getting started](https://github.com/codx-junior/codx-junior/blob/main/docs/getting-started.md).

---

**Next:** [What ships in 0.0.1](/0.0.1) · [Feature reference](/codx-junior.features) · [Home](/home)
