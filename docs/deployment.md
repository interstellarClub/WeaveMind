# Local Deployment

## Requirements

- macOS Apple Silicon or a compatible Python environment
- Python 3.12
- Node.js 20+
- uv
- OpenClaw with the official QQ Bot plugin for the QQ entry point

## Start

```bash
cp .env.example .env
uv sync --all-groups
uv run alembic upgrade head
PYTHONPATH=backend uv run python scripts/create_user.py \
  --username owner --password 'replace-with-a-strong-password' --name Owner
scripts/start_all.sh
```

Open `http://127.0.0.1:5173`.

## Local data

The default configuration keeps all authoritative data on the user's computer:

```text
data/sqlite/weavemind.db
data/ladybug/weavemind.lbug
data/objects/
data/reports/
```

Do not point `DATABASE_URL` at a remote database or place an actively used
SQLite/LadybugDB file inside a real-time cloud-sync directory. The application
rejects non-local relational database hosts during startup and migration.

## OpenClaw QQ setup

```bash
openclaw plugins install @tencent-connect/openclaw-qqbot
openclaw channels add --channel qqbot --token "AppID:AppSecret"
openclaw channels status --probe
```

Set a strong `INTERNAL_API_TOKEN` in `.env`, start WeaveMind, then generate a
pairing code from the Web settings page and send it to the bot in a QQ private
chat. The Bridge must call only the restricted internal endpoints listed in
`docs/architecture.md`; it must never receive SQLite/LadybugDB paths or direct
graph access.

## Backup

Stop API and Worker before copying LadybugDB. Then run:

```bash
uv run python scripts/backup.py --output data/backups/manual-01
```

The script uses SQLite's backup API and creates a SHA-256 manifest.

## Restore

```bash
uv run python scripts/restore.py \
  --backup data/backups/manual-01 --force
```

Existing Ladybug/object/report directories are moved to `*.pre-restore`.

## Remote deployment

- Do not expose LadybugDB files or SQLite over the network.
- Keep one API process as the sole graph writer.
- Terminate TLS at a trusted reverse proxy.
- Replace `SESSION_SECRET` and `INTERNAL_API_TOKEN`.
- Keep `/internal/v1` inaccessible from the public internet.
- Remote access does not move authoritative Graph/SQLite data to a cloud
  database. A future multi-machine design requires a separate Graph API owner;
  it must not let two writers open the same LadybugDB file.

