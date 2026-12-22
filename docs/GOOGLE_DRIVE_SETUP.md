# Google Drive Backend Integration Setup Guide

JNANASIRI keeps your Google Drive folder **100% private** and streams PDFs strictly through the authenticated FastAPI backend proxy. Students never see the Google Drive URL, folder ID, file ID, or any direct download/sharing link.

## Target Private Folder
- Existing folder: `https://drive.google.com/drive/folders/1waFmvb_HGNXrmmSPM2lRLx87QlLj8BkA`
- Folder ID (backend env ONLY): `1waFmvb_HGNXrmmSPM2lRLx87QlLj8BkA`
- **Important:** Keep this folder set to **Restricted** (never "Anyone with the link").

## Option 1: Service Account (Recommended for Production)
1. Open [Google Cloud Console](https://console.cloud.google.com/) and create/select a project.
2. Go to **APIs & Services → Library** and enable **Google Drive API**.
3. Go to **IAM & Admin → Service Accounts** and create a service account (e.g., `jnanasiri-drive-reader`).
4. Under the service account's **Keys** tab, create a new **JSON** key. Never commit this file to Git.
5. Copy the service account email (e.g., `jnanasiri-drive-reader@<project>.iam.gserviceaccount.com`).
6. Open your private Google Drive folder → **Share** → add the service account email as **Viewer** (uncheck "Notify people").
7. Configure `backend/.env`:
   ```env
   GOOGLE_DRIVE_FOLDER_ID=1waFmvb_HGNXrmmSPM2lRLx87QlLj8BkA
   GOOGLE_SERVICE_ACCOUNT_FILE=/absolute/path/to/service-account.json
   # OR for Render/Railway deployments (base64-encode the JSON):
   # GOOGLE_SERVICE_ACCOUNT_JSON_B64=<base64 string>
   ```
8. Optionally organize PDFs into subfolders named `Kannada` and `English` inside your root folder.
9. Restart the backend, log in to **Admin Control Centre → Drive Integration**, click **Test Connection**, then **Sync PDFs from Private Folder**.

## Option 2: OAuth 2.0 Refresh Token
Set these variables in `backend/.env`:
```env
GOOGLE_DRIVE_FOLDER_ID=1waFmvb_HGNXrmmSPM2lRLx87QlLj8BkA
GOOGLE_OAUTH_CLIENT_ID=...
GOOGLE_OAUTH_CLIENT_SECRET=...
GOOGLE_OAUTH_REFRESH_TOKEN=...
```

## Security Status Behavior
If credentials are not configured, the Admin Control Centre explicitly reports `NOT_CONFIGURED` and never fakes a live Drive connection. Local private PDF uploads (`backend/private_storage/`) remain fully functional with the same RBAC, hidden proxy streaming, and dynamic student watermarking.
