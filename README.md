# Neuro-Symbolic Student Performance System

FastAPI backend and static HTML dashboard recovered from the supplied Colab notebook.

## Local run
From `backend/`:
```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
```
Open http://127.0.0.1:8000

## Demo accounts
Password for notebook demo accounts: `demo123`
- aarav@example.com
- rahul@example.com
- priya@example.com
- teacher@demo.com
- admin@demo.com

## Deployment
Render configuration is included in `render.yaml`. Set `DATABASE_URL` to a managed PostgreSQL connection string before deployment. The included in-memory session store is suitable only for a single-instance demo; replace with persistent server-side sessions/JWT before production use. Review endpoint authorization before using real student data.
