# SmartPrinter Security & Privacy Architecture

1. **Password Security**: Argon2id hashing (`argon2-cffi`) with enforced password complexity rules.
2. **Short-Lived Tokens & Revocation**: JWT access tokens (30 min default) + refresh tokens with database-verified `token_version`; signing out immediately revokes all active tokens.
3. **Strict Multi-Shop Tenant Isolation**:
   - Every shop endpoint passes through `get_shop_context`, verifying an active `ShopEmployee` record for the exact `(shop_id, user_id)` pair.
   - All document downloads enforce `PrintDocument.shop_id == ctx.shop.id` and `PrintDocument.request_id == request_id`.
   - Platform Administrators are intentionally denied access to `/shops/{shop_id}/requests/.../download` unless explicitly made an employee of that shop.
4. **Zero Public Document URLs & Encryption at Rest**:
   - Customer documents are encrypted with Fernet (AES-128-CBC + HMAC-SHA256) prior to writing outside any web root (`LocalEncryptedStorage` or `S3StorageBackend` with SSE-AES256).
   - Path traversal attempts in storage keys are rejected.
   - Downloads return `Cache-Control: no-store, no-cache, must-revalidate` and write an `AuditLog` entry.
5. **Upload Hardening**:
   - Filename sanitization, extension allow-list, size limits, and **magic-byte header verification** (PDF `%PDF-`, PNG `\x89PNG`, JPEG `\xff\xd8\xff`, DOCX ZIP archive containing `word/document.xml`).
   - Optional ClamAV `INSTREAM` malware scanning when `CLAMAV_HOST` is configured.
   - Sliding-window rate limiting on API and upload endpoints (`SecurityHeadersMiddleware`).
6. **Mandatory Document Retention & Secure Erasure**:
   - Every `PrintRequest` receives a bounded `retention_expires_at` timestamp (default 24 hours).
   - Shops can enable `delete_after_print` to wipe files immediately upon print completion.
   - A background retention sweeper overwrites expired encrypted blobs with zero bytes before unlinking and logs `documents.purged`.
7. **Desktop Credential Protection**:
   - Refresh tokens persisted by the Windows Desktop App are encrypted using Windows DPAPI (`win32crypt.CryptProtectData`).
   - Document previews render in memory and clear pixel buffers on dialog close.
