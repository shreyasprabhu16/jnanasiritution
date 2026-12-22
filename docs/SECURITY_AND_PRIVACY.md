# Security, Privacy & Honest Protection Limits

## Implemented Controls
1. **Authentication & Password Storage**
   - Passwords hashed exclusively with **Argon2id** (`argon2-cffi`). Plain-text passwords are never stored, logged, or returned in API responses.
   - Student initial DOB password (`DDMMYYYY`) is hashed immediately upon approval and requires immediate replacement on first login (`must_change_password = true`, enforced server-side with HTTP `403`).
   - Teacher accounts can only be created by Admin and also force a password change on first login.
   - Server-side sessions stored in `user_sessions` (SHA-256 token hash) backed by `HttpOnly`, `SameSite`, and `Secure` (production) cookies.
   - CSRF protection via double-submit token (`jnanasiri_csrf` cookie + `X-CSRF-Token` header).
   - Login rate limiting (per IP) and account lockout after 5 consecutive failed attempts.
2. **Role-Based Access Control (RBAC)**
   - Every endpoint checks role, ownership, active account status, and session revocation.
   - **Study Materials:** Enforced in the backend (`GET /api/materials*`) to allow **ONLY approved 10th Standard students**, strictly isolated by medium (Kannada vs English). 8th and 9th Standard requests are rejected with `403 Forbidden` and logged in `material_access_logs`.
   - Zero Google Drive URLs, folder IDs, or file IDs are ever serialized to frontend or student API responses.
3. **Child Data Protection (Indian DPDP Act Alignment)**
   - Mandatory verifiable **Parent/Guardian Consent** checkbox + server timestamp captured during registration.
   - Minimum necessary data collected for educational administration.
   - Separate access per role; students can view only their own record.
   - Audit logs (`security_audit_logs`, `attendance_audit_logs`, `material_access_logs`) record administrative actions and material access.
4. **Honest Screenshot Protection Limits**
   - Web browsers **cannot** guarantee complete prevention of OS-level screenshots, screen recording software, developer tools inspection, or photographing the screen with an external camera.
   - JNANASIRI implements strong practical **deterrence**: canvas-based PDF rendering (no download/print/save buttons), disabled text selection/right-click/copy/print shortcuts, visibility-change blur, `Cache-Control: no-store`, and a **unique diagonal repeating watermark** containing the logged-in student's name, ID, class, medium, and timestamp.
   - For hardware-enforced screenshot/screen-recording blocking on Android devices, see `docs/ANDROID_FLAG_SECURE.md`.
