# Backend APIs and dataset explorer

`backend/` is the FastAPI app that serves the whole deliverable: the dashboard site (`demo/site`) at `/`, this React dataset explorer at `/explorer/`, the data APIs over the curated CSVs (`/api/...`), the model APIs (`/api/model/...`, `backend/model_api.py`), the ERC-8004 agent APIs (`/api/agents/...`, `backend/agents_api.py`, data from `demo/script/build_agents.py`) and API docs at `/docs`. To deploy it, see [../DEPLOY.md](../DEPLOY.md).

`frontend/` is the dataset explorer comparing **v1** (`dapp_data/`) and **v2** (`dapp_data_v2/`). Build it for the backend with `npm run build:explorer` (base path `/explorer/`). For development, `npm run dev` serves it on :5173 with /api proxied to :8000.

## Run (dev)

From the project root:

```powershell
.\dashboard\run.ps1
```

Or manually:

```powershell
# terminal 1 — API
cd dashboard\backend
..\..\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000 --reload

# terminal 2 — UI
cd dashboard\frontend
npm run dev
```

Open http://127.0.0.1:5173

## Production build

```powershell
cd dashboard\frontend
npm run build:explorer
cd ..\backend
..\..\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Then open http://127.0.0.1:8000 for the dashboard and http://127.0.0.1:8000/explorer/ for this explorer (FastAPI serves `frontend/dist` there).

## Live data

The backend loads CSVs into an in-memory DuckDB (never opens the pipeline’s `dapp_v2.duckdb`).  
A file watcher reloads when output CSVs settle after a write, and `/api/events` pushes `dataVersion` + pipeline status parsed from `dapp_data_v2/run.log`.
