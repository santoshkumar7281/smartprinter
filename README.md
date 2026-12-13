# SmartPrinter — QR-Based Smart Printing Management Platform

**Printing Made Smarter. Queues Made Simpler.**

SmartPrinter is a complete, production-oriented commercial software platform designed for xerox shops, photocopy centres, printing shops, cyber cafes, colleges, and office print centres. Customers scan a counter QR code to upload documents and select print options without installing any app or sharing WhatsApp numbers; shop operators receive real-time desktop alerts, preview documents securely, print through real Windows printer drivers, track Windows Print Spooler status, and manage billing and automatic privacy deletion.

---

## Architecture

SmartPrinter consists of three connected applications:

1. **Backend API (`backend/`)** — Python 3.12 + FastAPI + SQLAlchemy 2.0 + Alembic + PostgreSQL (production) / SQLite (local dev) + WebSockets (with optional Redis pub/sub fan-out) + encrypted private object storage (local or S3-compatible).
2. **Web Platform (`web/`)** — React 18 + TypeScript + Vite + Tailwind CSS:
   - 12-page Commercial SaaS Marketing Website (light/dark themes, interactive workflow preview)
   - 6-Step Shop Registration & Onboarding Wizard (with local desktop printer auto-detection bridge)
   - Mobile-First Customer QR Upload Portal (`/s/:shopSlug`) & Live Account-Free Tracking (`/track/:trackingToken`)
   - Shop Owner & Staff Operations Dashboard (`/dashboard`)
   - Platform Administration Console (`/admin`)
3. **Windows Desktop Application (`desktop/`)** — Python 3.12 + PySide6 + `pywin32` + `pypdfium2` + `reportlab` + `python-docx`:
   - Real Windows printer discovery (`EnumPrinters`) and driver capability probing (`DeviceCapabilities`)
   - Native Windows GDI printing with `DEVMODE` (copies, colour/monochrome, duplex, paper size, orientation, page ranges)
   - Honest Windows Print Spooler job tracking (`SUBMITTED`, `PROCESSING`, `COMPLETED`, `FAILED`, `STATUS_UNKNOWN`)
   - Built-in secure document previewer (PDF, DOCX, JPG, JPEG, PNG)
   - Offline SQLite queue cache, duplicate-print protection, auto-reconnecting WebSockets, Windows tray alerts & sound chime
   - Distributable Windows 10/11 installer (`installer/`)

---

## Quick Start (Local Development)

### Prerequisites
- Python **3.12** (64-bit)
- Node.js **20+** & npm **10+**
- Windows **10 or 11** (64-bit) for the Desktop Application & Windows Print Spooler integration

### 1. Environment Configuration
Copy `.env.example` to `.env` and customize secrets before production use:
```powershell
Copy-Item .env.example .env
```

### 2. Run the Backend API (`http://localhost:8000`)
```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\alembic upgrade head
.\.venv\Scripts\uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
- Interactive OpenAPI Swagger Docs: `http://127.0.0.1:8000/docs`
- Health Check: `http://127.0.0.1:8000/health`
- Seeded dev accounts (created automatically when `APP_ENV != production`):
  - **Demo Shop Owner**: `owner@apexprint.in` / `DemoShop123!` (Customer QR Portal: `/s/apex-xerox-pune`)
  - **Platform Admin**: `admin@smartprinter.in` / `ChangeMeAdmin123!`

### 3. Run the Web Application (`http://localhost:5173`)
```powershell
cd web
npm install
npm run dev
```

### 4. Run the Windows Desktop Application
```powershell
cd desktop
py -3.12 -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python main.py
```

### 5. Build the Distributable Windows 10/11 Installer
```powershell
.\installer\build_installer.ps1
```
Outputs:
- Compiled desktop bundle: `desktop\dist\SmartPrinter\SmartPrinter.exe`
- Distributable Windows 64-bit Setup executable: `dist\installer\SmartPrinter-Setup-1.0.0-Win64.exe`
- Production Inno Setup script (for signed CI/CD releases): `installer\SmartPrinter.iss`

> **OS Support Notice:** SmartPrinter Desktop targets **Windows 10 and Windows 11 (64-bit)**. Windows 7 and Windows 8 are separate legacy targets and are intentionally excluded without dedicated testing.

---

## Automated Testing

### Backend (`pytest`)
```powershell
cd backend
.\.venv\Scripts\pytest -v
```
Covers registration, email verification, JWT auth & logout revocation, RBAC, magic-byte & size validation, multi-file uploads, pricing & volume rules, atomic concurrent queue numbering, strict tenant isolation, retention auto-deletion, QR PNG/PDF posters, CSV/PDF reports, WebSockets, and platform administration.

### Frontend (`vitest`)
```powershell
cd web
npm run test
npm run build
```

### Windows Desktop (`pytest` + `pytest-qt`)
```powershell
cd desktop
.\.venv\Scripts\pytest -v
```
Tests real Windows Print Spooler discovery, capability mismatch detection, PDF/DOCX/PNG rendering & page ranges, live Windows GDI print submission to `Microsoft Print to PDF`, error handling, offline SQLite cache, duplicate-print guard, secure temp wipe, and PySide6 preview UI.

---

## External Infrastructure & Cost Transparency

Core QR printing works **with \$0 in paid third-party API keys**:

| Component | Local Dev | Production Recommendation | Associated Cost |
|---|---|---|---|
| **Database** | SQLite (`smartprinter_dev.db`) | PostgreSQL 16 (self-hosted Docker or managed RDS/Neon/Supabase) | Free self-hosted / standard cloud DB cost |
| **Queue / WS Fan-out** | In-process WebSocket hub | Redis 7 (multi-worker pub/sub) | Free self-hosted / standard cloud Redis cost |
| **Document Storage** | Encrypted local disk (`./storage_data`) | Encrypted block volume or S3 / Cloudflare R2 / MinIO | Standard cloud storage GB cost |
| **HTTPS / TLS** | Local HTTP | Nginx + Let's Encrypt TLS certificate | Free (Let's Encrypt) + domain cost |
| **Email Verification** | Dev logs verification code | Any SMTP relay (Brevo/SES/Postmark/SMTP) | Free tier or standard SMTP cost |
| **Malware Scanning** | Skipped if unconfigured | Optional self-hosted ClamAV `clamd` container (`CLAMAV_HOST`) | Free open-source (CPU/RAM on host) |
| **Payments** | Manual Cash / UPI / Card counter tracking | Strictly optional — no gateway fee unless shop opts in | \$0 |

---

## Additional Documentation
- [API Reference](docs/API.md)
- [Security & Privacy Architecture](docs/SECURITY.md)
- [Production Deployment & Backups](docs/DEPLOYMENT.md)
