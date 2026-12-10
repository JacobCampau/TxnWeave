# Local setup

How to run your own copy of TxnWeave. All commands are run from the repo root unless a step says otherwise.

## Option 1: Docker Compose (recommended)

You need Docker with the Compose plugin.

```bash
docker compose up -d --build
```

- Web app: http://localhost:5173
- API: http://localhost:8000 (all endpoints start with `/api`)

Both ports listen on `127.0.0.1` only, so the app can't be reached from other machines.

Your data is saved automatically to a SQLite database on the `txnweave-data` Docker volume. It survives `docker compose down` and rebuilds. To delete all data, run `docker compose down -v`.

## Option 2: Run without Docker

You need Python 3.12 or newer and Node.js 22.

### API

```bash
cd apps/api
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
uvicorn txnweave_api.main:app --reload --port 8000
```

The database goes to `./data/txnweave.db`, relative to the folder you start the server from. Set `TXNWEAVE_DB_PATH` to put it somewhere else.

### Web

In `apps/web/vite.config.ts`, change the proxy target from `http://api:8000` to `http://localhost:8000`. The default target is the Docker Compose service name, which only works inside Compose. Then run:

```bash
cd apps/web
npm install
npm run dev
```

Open http://localhost:5173.

## Running the tests

```bash
(cd apps/api && pytest)      # backend (needs the [dev] install above)
(cd apps/web && npm test)    # frontend
```
