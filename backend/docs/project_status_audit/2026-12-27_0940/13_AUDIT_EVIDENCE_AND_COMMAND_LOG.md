# 13 — Audit Evidence and Command Log

*(All outputs sanitized; zero credentials, tokens, or personal customer records included.)*

| Check ID | Command / Inspection Method | Target | Status | Exit Code | Sanitized Result | Evidence Type |
|---|---|---|---|---:|---|---|
| **CHK-01** | `Get-Date`, `Get-ChildItem` | Workspace root, `backend/`, `frontend/` | Completed | `0` | Verified `C:\Users\sudha\ShopEase`, `.venv`, `docs`, `tests`, `postgresql`, `src` | Direct observation |
| **CHK-02** | `git rev-parse`, `git branch`, `git log`, `git status`, `git remote` | Local Git repo | Completed | `0` | Branch `main`, commit `5cfcf74`, `184` tracked files, clean working tree | Direct observation |
| **CHK-03** | `git ls-remote origin` (`BypassSandbox: true`) | Private GitHub remote | Completed | `0` | `HEAD` & `refs/heads/main` = `5cfcf740d1e4d0d3f0feb8061cda0284caa00423` (in sync) | Direct observation |
| **CHK-04** | `Get-FileHash -Algorithm SHA256` | `shopease.db`, `staging_shopease.db` | Completed | `0` | Prod `E7CB3585...` (`471,040` B); Staging `DFB871AD...` (`565,248` B) | Direct observation |
| **CHK-05** | `python --version`, `node --version`, `npm.cmd --version`, `pip list` | Dev environment | Completed | `0` | Python `3.14.2`, FastAPI `0.165.2`, Uvicorn `0.55.0`, Node `v26.14.0`, npm `11.21.3`, Git `2.51.0`; `psycopg` absent | Direct observation |
| **CHK-06** | `Get-Service *postgres*`, `Test-Path` PG/Docker | PostgreSQL & Docker | Partial/Blocked | `1` | `Get-Service` blocked by sandbox SCM; `C:\Program Files\PostgreSQL` & `Docker` = `False` | Direct observation |
| **CHK-07** | `Get-NetTCPConnection -State Listen` | Ports `5173,5174,8000,8001,5432,80,443` | Completed | `0` | Empty output — no local servers or PostgreSQL listening | Direct observation |
| **CHK-08** | Read-only SQLite script (`?mode=ro`) | `shopease.db`, `staging_shopease.db` | Completed | `0` | Both `integrity_check=ok`, `foreign_key_check=[]`, `0` anomalies; Prod `44` tables, Staging `46` tables | Direct observation |
| **CHK-09** | `Select-String` / `read_file` | `main.py`, `database.py`, `db_adapter.py`, `pdf_generator.py`, `client.js`, `App.jsx` | Completed | `0` | `188` routes, `PBKDF2-HMAC-SHA256` (`310000`), `loyalty_settings` `(0,0)`, `latin-1` PDF | Direct observation |
| **CHK-10** | `python -m unittest` (9 isolated Phase 7–8 suites) | `backend/tests/` | Completed | `0` | `57` tests run in `56.413s`: `52` passed, `0` failed, `5` live PG skipped | Newly executed test |
| **CHK-11** | `npm.cmd run lint` (`oxlint`) | `frontend/src/` | Completed | `0` | `34` files: `0` errors, `33` warnings (`420ms`) | Newly executed check |
| **CHK-12** | `Test-Path backend\docs\github_private_repository_upload_report.md` | Docs | Completed | `0` | `False` (file does not exist) | Direct observation |
| **CHK-13** | Live browser QA / `pip-audit` / Live PG tests | Browser, `pip-audit`, PG | **Skipped / Not Verified** | — | Servers stopped, `pip-audit` not installed, Gates A–E unapproved | Audit limitation |
