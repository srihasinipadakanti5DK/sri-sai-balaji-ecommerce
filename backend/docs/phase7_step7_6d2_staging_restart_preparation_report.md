# Phase 7 — Step 7.6D-2: Staging Backend Restart Preparation Report

**Project:** Sri Sai Balaji Kirana and General Stores (`C:\Users\sudha\ShopEase`)  
**Status:** **READY FOR RESTART APPROVAL** (No server was stopped or restarted; no tunnel was started.)

---

## 1. Pre-Restart Process & Tool Inspection
- **Staging Backend Task to Stop & Restart:** `2836fc1c-d5c9-4e0c-85bd-c9b56b8f0203/task-2540` (`RUNNING`, PID `3428`, started `2026-12-09T14:57:25Z`)
  - Confirmed bind address & port: `127.0.0.1:8001`
  - Confirmed environment: `SHOPEASE_ENV="staging"`, `RAZORPAY_MODE="test"`, `SHOPEASE_CORS_ORIGINS="http://localhost:5174"`
  - Confirmed database: `C:\Users\sudha\ShopEase\backend\staging_shopease.db`
- **Staging Frontend Task (Will Remain Untouched):** `2836fc1c-d5c9-4e0c-85bd-c9b56b8f0203/task-2563` (`RUNNING` on `http://localhost:5174/`)
- **Cloudflare Tunnel (`cloudflared`):**
  - Installed version: `cloudflared version 2026.12.0 (built 2026-12-03T06:32 UTC)` (`C:\Program Files (x86)\cloudflared\cloudflared.exe`)
  - Running tunnel processes: `0` (`TUNNEL_PROCESSES=0`)

## 2. Database Metadata & Integrity Status (Read-Only)
- **Production Database (`backend/shopease.db`) — NOT CONNECTED / UNCHANGED:**
  - `size=471040` bytes, `mtime=1796818727.5901577`, `45` tables
  - `PRAGMA integrity_check`: `[('ok',)]`
  - `PRAGMA foreign_key_check`: `[]`
  - Row counts: `users=5`, `products=6`, `orders=1`, `invoices=1`, `payments=0`, `stock_movements=0`
- **Staging Database (`backend/staging_shopease.db`) — HEALTHY:**
  - `size=516096` bytes, `mtime=1796828734.8136756`, `47` tables
  - `PRAGMA integrity_check`: `[('ok',)]`
  - `PRAGMA foreign_key_check`: `[]`

## 3. Restart Preparation & `.env` Verification (No Secrets Printed)
- `backend/.env` exists: **PASS**
- `RAZORPAY_MODE` equals `test`: **PASS**
- `RAZORPAY_KEY_ID` present & `rzp_test_` prefix: **PASS**
- `RAZORPAY_KEY_SECRET` present: **PASS**
- `RAZORPAY_WEBHOOK_SECRET` present: **PASS**
- `SHOPEASE_ENV` equals `staging`: **PASS**
- `SHOPEASE_DB_PATH` resolves to `C:\Users\sudha\ShopEase\backend\staging_shopease.db`: **PASS**

## 4. Exact Restart Plan (Awaiting Approval)
- **Exact process/task to stop:** `2836fc1c-d5c9-4e0c-85bd-c9b56b8f0203/task-2540` (PID `3428`)
- **Exact restart command:**
  ```powershell
  $env:PYTHONPATH = "C:\Users\sudha\ShopEase\backend"; $env:SHOPEASE_ENV = "staging"; $env:SHOPEASE_DB_PATH = "C:\Users\sudha\ShopEase\backend\staging_shopease.db"; $env:SHOPEASE_CORS_ORIGINS = "http://localhost:5174"; $env:RAZORPAY_MODE = "test"; C:\Users\sudha\ShopEase\backend\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8001
  ```
- **Confirmed staging database path:** `C:\Users\sudha\ShopEase\backend\staging_shopease.db`
- **Confirmed bind address and port:** `127.0.0.1:8001`
- **Frontend task `task-2563`:** Will remain running and untouched.
- **Production database (`backend/shopease.db`):** Will **not** be used.

## 5. Approval Required
Waiting for explicit user approval to stop and restart only staging backend `task-2540` on `127.0.0.1:8001`.
