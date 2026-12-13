# SmartPrinter REST & WebSocket API Reference

Base prefix: `/api/v1` (Interactive OpenAPI schema available at `/docs` and `/redoc`).

## System
| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/health` | Public | Database & encrypted storage readiness health check |

## Authentication (`/api/v1/auth`)
| Method | Path | Auth | Description |
|---|---|---|---|
| `POST` | `/auth/register-shop` | Public | Steps 1 & 2: Register shop + owner account, issue verification code + JWTs |
| `POST` | `/auth/verify-email` | Public | Verify 6-digit email verification code |
| `POST` | `/auth/resend-verification` | Public | Re-issue 6-digit email verification code |
| `POST` | `/auth/login` | Public | Sign in with email/password -> short-lived access JWT + refresh JWT |
| `POST` | `/auth/refresh` | Public | Rotate access & refresh tokens |
| `POST` | `/auth/logout` | Bearer | Revoke all active sessions via `token_version` increment |
| `GET` | `/auth/me` | Bearer | Current user profile & shop memberships |

## Shop Management (`/api/v1/shops/{shop_id}`)
All routes strictly enforce tenant isolation (active membership in `{shop_id}`).

| Method | Path | Role | Description |
|---|---|---|---|
| `GET` | `/shops/{shop_id}` | Any staff | Shop profile, settings, printers, desktop online status, upload URL |
| `PATCH` | `/shops/{shop_id}` | Owner/Manager | Update shop profile & open/paused availability |
| `POST` | `/shops/{shop_id}/logo` | Owner/Manager | Upload shop logo (PNG/JPEG, max 2 MB) |
| `PATCH` | `/shops/{shop_id}/settings` | Owner/Manager | Update rates, accepted formats, paper sizes, hours, retention policy |
| `POST` | `/shops/{shop_id}/onboarding` | Owner/Manager | Update onboarding step (1–6) and completion flag |
| `POST` | `/shops/{shop_id}/desktop-heartbeat` | Any staff | Mark Windows desktop online & sync live printer statuses |
| `GET/POST` | `/shops/{shop_id}/printers` | Staff / Mgr | List or upsert printers |
| `POST` | `/shops/{shop_id}/printers/sync` | Any staff | Bulk-sync discovered Windows printers from Desktop App |
| `DELETE` | `/shops/{shop_id}/printers/{printer_id}` | Owner/Manager | Remove printer |
| `GET/POST/DELETE` | `/shops/{shop_id}/pricing-rules` | Staff / Mgr | Manage volume/paper/colour pricing rule overrides |
| `GET/POST/PATCH/DELETE` | `/shops/{shop_id}/employees` | Owner | Manage shop employees (`manager`, `operator`) |
| `GET` | `/shops/{shop_id}/qr/png` | Any staff | Download high-contrast shop QR PNG |
| `GET` | `/shops/{shop_id}/qr/poster.pdf` | Any staff | Download printable A4 QR counter poster PDF |
| `GET` | `/shops/{shop_id}/notifications` | Any staff | List shop notifications |
| `GET` | `/shops/{shop_id}/audit-logs` | Owner/Manager | View shop security audit logs |

## Queue, Documents & Print Jobs (`/api/v1/shops/{shop_id}/requests`)
| Method | Path | Role | Description |
|---|---|---|---|
| `GET` | `/shops/{shop_id}/requests` | Any staff | List active FIFO queue (`active_only=true`) or full history |
| `GET` | `/shops/{shop_id}/requests/{id}` | Any staff | Request details, documents & spooler jobs |
| `GET` | `/shops/{shop_id}/requests/{id}/documents/{doc_id}/download` | Any staff | Authenticated decrypted document stream (`Cache-Control: no-store`, audited) |
| `POST` | `/shops/{shop_id}/requests/{id}/approve` | Any staff | Atomically lock & approve request (supports `expected_version`) |
| `POST` | `/shops/{shop_id}/requests/{id}/reject` | Any staff | Reject request with mandatory reason |
| `POST` | `/shops/{shop_id}/requests/{id}/cancel` | Any staff | Cancel active request |
| `POST` | `/shops/{shop_id}/requests/{id}/retry` | Any staff | Re-queue a `FAILED` request |
| `POST` | `/shops/{shop_id}/requests/{id}/jobs` | Any staff | Record real Windows Spooler job submission |
| `PATCH` | `/shops/{shop_id}/requests/{id}/jobs/{job_id}` | Any staff | Update spooler status (`PROCESSING`, `COMPLETED`, `FAILED`, `STATUS_UNKNOWN`) |
| `POST` | `/shops/{shop_id}/requests/{id}/purge-documents` | Any staff | Immediately wipe customer documents |
| `POST` | `/shops/{shop_id}/requests/{id}/payments` | Any staff | Record manual cash/UPI/card payment |

## Billing & Exports (`/api/v1/shops/{shop_id}`)
| Method | Path | Role | Description |
|---|---|---|---|
| `GET` | `/shops/{shop_id}/dashboard` | Any staff | Real-time KPI summary |
| `GET` | `/shops/{shop_id}/analytics` | Any staff | Daily/weekly/monthly earnings, page breakdown, 14-day series |
| `GET` | `/shops/{shop_id}/reports/export.csv` | Owner/Manager | Download CSV billing export |
| `GET` | `/shops/{shop_id}/reports/export.pdf` | Owner/Manager | Download formatted PDF billing report |

## Customer QR Portal & Public (`/api/v1/public`)
| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/public/plans` | Public | Active SaaS subscription plans |
| `GET` | `/public/shops/{slug}` | Public | Shop details, availability, pricing & capabilities for QR upload page |
| `GET` | `/public/shops/{slug}/logo` | Public | Shop branding logo only |
| `POST` | `/public/shops/{slug}/quote` | Public | Authoritative pre-submission price calculation |
| `POST` | `/public/shops/{slug}/requests` | Public | Multipart multi-file upload + JSON print options -> returns queue number & tracking token |
| `GET` | `/public/track/{tracking_token}` | Token | Account-free customer status page |
| `POST` | `/public/track/{tracking_token}/cancel` | Token | Customer cancellation while still `UPLOADED` / `WAITING_APPROVAL` |
| `POST` | `/public/support/contact` | Public | Submit contact/support request |

## Platform Administration (`/api/v1/admin`)
Requires `is_platform_admin = true`. Zero endpoints expose shop customer documents.
- `GET /admin/health`
- `GET /admin/shops`, `PATCH /admin/shops/{shop_id}`
- `GET /admin/plans`, `POST /admin/plans`, `PATCH /admin/plans/{plan_id}`
- `GET /admin/support`, `PATCH /admin/support/{support_id}`

## WebSockets
- `WS /api/v1/ws/shop/{shop_id}?token=<jwt>&client=desktop|web` — Real-time shop notifications (`request.created`, `request.updated`, `ping`/`pong`).
- `WS /api/v1/ws/track/{tracking_token}` — Real-time customer tracking updates.
