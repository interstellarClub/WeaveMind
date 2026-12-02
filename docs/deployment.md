# Local Deployment

## Requirements

- macOS Apple Silicon or a compatible Python environment
- Python 3.12
- Node.js 20+
- uv

## Start

```bash
uv sync --all-groups
uv run alembic upgrade head
PYTHONPATH=backend uv run python scripts/create_user.py \
  --username owner --password 'replace-with-a-strong-password' --name Owner
scripts/start_all.sh
```

Open `http://127.0.0.1:5173`.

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

