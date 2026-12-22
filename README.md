# JNANASIRI – Tuition Management System

**Tagline:** Quality Education – Bright Future  
**Experience:** 10+ Years of Teaching Excellence  
**Classes:** 8th, 9th & 10th Standard | **Mediums:** Kannada & English Medium

A complete, responsive, secure full-stack Tuition Management System built with **React + TypeScript + Tailwind CSS + Recharts**, **Python FastAPI**, and **PostgreSQL 16**.

## Key Features
- **3 Separate Login Pages & Dashboards:** Admin Control Centre, Teacher Dashboard, and Student Dashboard.
- **No Hardcoded Credentials:** First-time Admin created via `INITIAL_ADMIN_USERNAME`/`INITIAL_ADMIN_PASSWORD` env vars or one-time `/setup` using `ADMIN_SETUP_TOKEN`.
- **12-Field Student Registration:** Validates Indian phone numbers, prevents duplicates, captures parent consent, assigns unique Student ID (`JN1001`, ...), and queues for Admin approval.
- **Student Login Credentials:** Name-based unique username (with Student ID suffix on collision) + initial DOB password (`DDMMYYYY`), hashed with **Argon2id**, mandatory change on first login.
- **Admin-Only Teacher Accounts:** Assigned to specific class + medium pairs; forced password change on first login.
- **Dynamic Attendance & 75% Rule:** Duplicate prevention, holiday exclusion, automatic classification (`Excellent`, `Eligible`, `Warning`, `Critical Warning`), and audit logs.
- **Protected 10th Standard Study Materials:** Backend-enforced access restriction (8th & 9th denied with HTTP `403`), Kannada/English medium isolation, private Google Drive API proxy streaming (ZERO Drive URL/ID exposure), canvas PDF viewer with diagonal repeating student watermark and no download/share/print buttons.
- **Reports & Analytics:** Daily, weekly, monthly, student-wise, class-wise, medium-wise, below-75%, registration, and materials reports with **Excel** & **PDF** export.

## Local Setup

### Backend (FastAPI)
```bash
cd backend
cp .env.example .env
# Edit .env: set PostgreSQL DATABASE_URL, JWT_SECRET_KEY, and INITIAL_ADMIN_* or ADMIN_SETUP_TOKEN
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### Frontend (React + Vite)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

## PostgreSQL Schema & Docker
Run the full stack with PostgreSQL 16:
```bash
docker compose up --build
```

## Automated Verification Suite
```bash
cd backend
pytest -v
```

## Documentation
- [Google Drive Setup Guide](docs/GOOGLE_DRIVE_SETUP.md)
- [Deployment Guide](docs/DEPLOYMENT_GUIDE.md)
- [Security & Privacy](docs/SECURITY_AND_PRIVACY.md)
- [Android FLAG_SECURE Guide](docs/ANDROID_FLAG_SECURE.md)
- [PostgreSQL Backup & Recovery](backend/database/BACKUP_RECOVERY.md)
