# Deployment Guide (Vercel + Render/Railway + Managed PostgreSQL)

## 1. Managed PostgreSQL
1. Provision a PostgreSQL 16 database (Render Postgres, Railway Postgres, Supabase, or Neon).
2. Run `backend/database/schema.sql` (or allow FastAPI startup migrations to initialize tables automatically).
3. Copy the SQLAlchemy connection string using `psycopg` v3:
   `postgresql+psycopg://USER:PASSWORD@HOST:5432/DBNAME?sslmode=require`

## 2. Backend (Render / Railway)
- Root Directory: `backend`
- Build Command: `pip install -r requirements.txt`
- Start Command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers`
- Required Environment Variables:
  - `ENVIRONMENT=production`
  - `DATABASE_URL=postgresql+psycopg://...`
  - `JWT_SECRET_KEY=<64+ char random secret>`
  - `COOKIE_SECURE=true`
  - `COOKIE_SAMESITE=none` (if frontend and backend are on different domains; use `lax` if proxied through Vercel rewrites!)
  - `CORS_ORIGINS=https://your-frontend.vercel.app`
  - `INITIAL_ADMIN_USERNAME`, `INITIAL_ADMIN_PASSWORD` (or `ADMIN_SETUP_TOKEN`)
  - `GOOGLE_DRIVE_FOLDER_ID` + Service Account credentials (see `docs/GOOGLE_DRIVE_SETUP.md`)

## 3. Frontend (Vercel)
- Root Directory: `frontend`
- Build Command: `npm run build`
- Output Directory: `dist`
- Update `frontend/vercel.json` with your backend URL so `/api/*` proxies seamlessly (keeping `HttpOnly` cookies same-origin!).
- **Never** add Google Drive URLs, folder IDs, or API secrets as `VITE_*` variables.
