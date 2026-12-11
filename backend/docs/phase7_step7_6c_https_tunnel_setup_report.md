# Phase 7 — Step 7.6C: Secure HTTPS Staging Webhook Tunnel Setup Report

**Project:** Sri Sai Balaji Kirana and General Stores (`C:\Users\sudha\ShopEase`)  
**Current Stage:** Phase D — Ready for User Approval (Tunnel **NOT** started)

---

## 1. Installation Status
- `cloudflared`: **Not installed**
- `ngrok`: **Not installed**
- `winget`: **Available** (`C:\Users\sudha\AppData\Local\Microsoft\WindowsApps\winget.exe`)
- **Official Installation Method (Not Yet Executed):**
  - Package ID: `Cloudflare.cloudflared` (official Cloudflare distribution via Windows Package Manager `winget`, or official Cloudflare GitHub releases).
  - Command (requires approval to install): `winget install --id Cloudflare.cloudflared -e`
  - Quick tunnel mode (`cloudflared tunnel --url http://127.0.0.1:8001`) is temporary and requires no Cloudflare account or permanent hostname.

## 2. Staging Isolation Verification
- **Staging Backend Task (`task-2540`):** `RUNNING`
  - Command target: `uvicorn main:app --host 127.0.0.1 --port 8001`
  - `SHOPEASE_ENV`: `staging`
  - `SHOPEASE_DB_PATH`: `C:\Users\sudha\ShopEase\backend\staging_shopease.db`
  - `SHOPEASE_CORS_ORIGINS`: `http://localhost:5174`
  - `RAZORPAY_MODE`: `test`
  - Startup log (`task-2540.log`): `Uvicorn running on http://127.0.0.1:8001`
- **Staging Frontend Task (`task-2563`):** `RUNNING` on `http://localhost:5174/` (will **not** be exposed by the tunnel).
- **Port 8000 / Production Backend:** Not targeted by any tunnel. `backend/shopease.db` will **not** be exposed.
- **Unverified Check:** Live HTTP request to `http://127.0.0.1:8001/api/health` was **not executed** per user instruction to perform read-only inspection only without running the health endpoint command.

## 3. Security Audit
- **Webhook Signature Validation:** Confirmed in `backend/main.py` (`@app.post("/api/payments/razorpay/webhook")`, lines 2563–2574): requires `RAZORPAY_WEBHOOK_SECRET`, requires `X-Razorpay-Signature`, and validates HMAC-SHA256 via `hmac.compare_digest`.
- **Filesystem / Database Exposure:** `backend/main.py` has no `StaticFiles` mounts or `FileResponse` routes exposing database files or arbitrary filesystem paths.
- **Access Controls:** Existing public, customer, and admin RBAC routes remain unchanged.
- **Identified Risk / Blocker Before Phase E:**
  1. `cloudflared` must be installed before a tunnel can be started.
  2. `task-2540` was started on `2026-12-09T14:57:25Z`, before Razorpay test credentials were saved to `backend/.env` in Phase 7.6B. Because `backend/database.py` loads `.env` at startup/import, `task-2540` will need to be restarted (with approval) so the running staging backend loads `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, and `RAZORPAY_WEBHOOK_SECRET`.

## 4. Tunnel Status
- **Status:** **NOT STARTED** (awaiting explicit user approval)
- **Exact Local Target URL:** `http://127.0.0.1:8001`
- **HTTPS URL:** N/A (not started)
- **Running Tunnel Task/Process ID:** N/A (not started)

## 5. Exact Next Step
Waiting for explicit user approval to:
1. Install official `Cloudflare.cloudflared` via `winget`,
2. Restart staging backend `task-2540` on `127.0.0.1:8001` (still exclusively on `staging_shopease.db` and `RAZORPAY_MODE=test`) so it loads the `.env` Razorpay test credentials, and
3. Start the temporary HTTPS tunnel to `http://127.0.0.1:8001`.
