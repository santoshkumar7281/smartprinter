# SmartPrinter Production Deployment Guide

## 1. Docker Compose Stack (PostgreSQL 16 + Redis 7 + FastAPI + Nginx)

1. Generate strong secrets:
   ```bash
   python -c "import secrets; print('JWT_SECRET_KEY=' + secrets.token_urlsafe(48))"
   python -c "from cryptography.fernet import Fernet; print('DOCUMENT_ENCRYPTION_KEY=' + Fernet.generate_key().decode())"
   ```
2. Create `deploy/.env` with `POSTGRES_PASSWORD`, `JWT_SECRET_KEY`, `DOCUMENT_ENCRYPTION_KEY`, `PLATFORM_ADMIN_PASSWORD`, `PUBLIC_WEB_URL`, `BACKEND_PUBLIC_URL`, and `CORS_ORIGINS`.
3. Launch the stack:
   ```bash
   cd deploy
   docker compose up -d --build
   ```
4. Enable HTTPS:
   - Obtain TLS certificates (e.g. Certbot / Let's Encrypt) and mount `fullchain.pem` & `privkey.pem` into `/etc/nginx/certs` in `deploy/docker-compose.yml`.
   - Uncomment the HTTPS server block and HTTP→HTTPS redirect in `deploy/nginx.conf`, and set `REQUIRE_HTTPS=true`.

## 2. Database Migrations
The backend Docker entrypoint runs `alembic upgrade head` automatically before starting Uvicorn workers. To run manually:
```bash
alembic upgrade head
```

## 3. Automated Database Backups
- Linux / Docker host (add to cron daily at 02:00 UTC):
  ```bash
  ./deploy/backup_db.sh
  ```
- Windows host (Schedule via Task Scheduler):
  ```powershell
  .\deploy\backup_db.ps1
  ```

## 4. Windows Desktop Distribution
Build the Windows 10/11 64-bit installer on a Windows build machine:
```powershell
.\installer\build_installer.ps1
```
Sign both `desktop\dist\SmartPrinter\SmartPrinter.exe` and `dist\installer\SmartPrinter-Setup-1.0.0-Win64.exe` with an Authenticode code-signing certificate (`signtool.exe`) before publishing to shop owners to prevent Windows SmartScreen warnings.
