from __future__ import annotations

import base64
import io
import json
from typing import Any

from fastapi import HTTPException, status

from app.config import get_settings

SCOPES = ["https://www.googleapis.com/auth/drive"]


class GoogleDriveService:
    """
    Backend-only Google Drive API v3 proxy.
    CRITICAL SECURITY INVARIANTS:
    - Never returns Google Drive URLs, sharing links, webViewLink, webContentLink, or folder IDs to Student APIs.
    - Never pretends the integration is live if credentials are missing.
    - Streams bytes strictly through authenticated backend endpoints.
    """

    def __init__(self) -> None:
        self.settings = get_settings()

    def get_admin_status(self) -> dict[str, Any]:
        s = self.settings
        has_folder = bool(s.GOOGLE_DRIVE_FOLDER_ID)
        has_sa = bool(s.GOOGLE_SERVICE_ACCOUNT_FILE or s.GOOGLE_SERVICE_ACCOUNT_JSON_B64)
        has_oauth = bool(
            s.GOOGLE_OAUTH_CLIENT_ID
            and s.GOOGLE_OAUTH_CLIENT_SECRET
            and s.GOOGLE_OAUTH_REFRESH_TOKEN
        )
        auth_mode = "SERVICE_ACCOUNT" if has_sa else ("OAUTH2" if has_oauth else "NOT_CONFIGURED")
        configured = has_folder and (has_sa or has_oauth)

        service_account_email = None
        if s.GOOGLE_SERVICE_ACCOUNT_JSON_B64:
            try:
                raw = base64.b64decode(s.GOOGLE_SERVICE_ACCOUNT_JSON_B64).decode("utf-8")
                service_account_email = json.loads(raw).get("client_email")
            except Exception:
                pass
        elif s.GOOGLE_SERVICE_ACCOUNT_FILE:
            try:
                with open(s.GOOGLE_SERVICE_ACCOUNT_FILE, "r", encoding="utf-8") as f:
                    service_account_email = json.load(f).get("client_email")
            except Exception:
                pass

        return {
            "configured": configured,
            "auth_mode": auth_mode,
            "folder_configured": has_folder,
            "kannada_subfolder_configured": bool(s.GOOGLE_DRIVE_KANNADA_FOLDER_ID),
            "english_subfolder_configured": bool(s.GOOGLE_DRIVE_ENGLISH_FOLDER_ID),
            "service_account_email": service_account_email,
            "message": (
                "Google Drive API backend integration is configured and ready."
                if configured
                else (
                    "Google Drive API credentials are NOT configured yet. "
                    "Add service account or OAuth 2.0 credentials to backend/.env and share your private "
                    "Drive folder with the service account email. See docs/GOOGLE_DRIVE_SETUP.md."
                )
            ),
            "setup_steps": [
                "1. Enable Google Drive API in Google Cloud Console.",
                "2. Create a Service Account (recommended) and download its JSON key (keep private, never commit).",
                "3. Keep your Google Drive folder RESTRICTED (not public) and share it as Viewer with the service account email.",
                "4. Set GOOGLE_DRIVE_FOLDER_ID and GOOGLE_SERVICE_ACCOUNT_FILE (or _JSON_B64) in backend/.env.",
                "5. Optionally organize PDFs inside Kannada and English subfolders and set their folder IDs in backend/.env.",
                "6. Restart the backend and click Sync Materials in the Admin Control Centre.",
            ],
        }

    def _build_client(self):
        s = self.settings
        if not s.drive_is_configured:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    "Google Drive API integration is not configured on this server. "
                    "Please configure backend environment credentials (see docs/GOOGLE_DRIVE_SETUP.md)."
                ),
            )
        try:
            from google.oauth2 import service_account
            from google.oauth2.credentials import Credentials
            from googleapiclient.discovery import build
        except ImportError as exc:
            raise HTTPException(
                status_code=500,
                detail="Google API client libraries are missing on the backend.",
            ) from exc

        if s.GOOGLE_SERVICE_ACCOUNT_JSON_B64:
            info = json.loads(base64.b64decode(s.GOOGLE_SERVICE_ACCOUNT_JSON_B64).decode("utf-8"))
            creds = service_account.Credentials.from_service_account_info(info, scopes=SCOPES)
        elif s.GOOGLE_SERVICE_ACCOUNT_FILE:
            creds = service_account.Credentials.from_service_account_file(
                s.GOOGLE_SERVICE_ACCOUNT_FILE, scopes=SCOPES
            )
        else:
            creds = Credentials(
                token=None,
                refresh_token=s.GOOGLE_OAUTH_REFRESH_TOKEN,
                token_uri="https://oauth2.googleapis.com/token",
                client_id=s.GOOGLE_OAUTH_CLIENT_ID,
                client_secret=s.GOOGLE_OAUTH_CLIENT_SECRET,
                scopes=SCOPES,
            )

        return build("drive", "v3", credentials=creds, cache_discovery=False)

    def test_connection(self) -> dict[str, Any]:
        service = self._build_client()
        folder_id = self.settings.GOOGLE_DRIVE_FOLDER_ID
        try:
            meta = service.files().get(fileId=folder_id, fields="id,name,mimeType").execute()
            return {
                "connected": True,
                "folder_name": meta.get("name"),
                "mime_type": meta.get("mimeType"),
                "message": "Successfully connected to private Google Drive folder via backend API.",
            }
        except Exception as exc:
            raise HTTPException(
                status_code=502,
                detail=f"Could not access configured private Drive folder: {type(exc).__name__}. Ensure the folder is shared with the service account.",
            )

    def list_pdfs_in_folder(self, folder_id: str | None = None) -> list[dict[str, Any]]:
        """Admin-only helper to discover private Drive PDF files for import/sync."""
        service = self._build_client()
        target_folder = folder_id or self.settings.GOOGLE_DRIVE_FOLDER_ID
        query = (
            f"'{target_folder}' in parents and trashed = false and "
            "(mimeType = 'application/pdf' or mimeType = 'application/vnd.google-apps.folder')"
        )
        results = []
        page_token = None
        while True:
            resp = (
                service.files()
                .list(
                    q=query,
                    fields="nextPageToken, files(id, name, mimeType, size)",
                    pageSize=100,
                    pageToken=page_token,
                )
                .execute()
            )
            for item in resp.get("files", []):
                if item.get("mimeType") == "application/pdf":
                    results.append({
                        "file_id": item["id"],
                        "name": item["name"],
                        "size": int(item.get("size") or 0),
                    })
                elif item.get("mimeType") == "application/vnd.google-apps.folder":
                    sub_files = self.list_pdfs_in_folder(item["id"])
                    for sf in sub_files:
                        sf["subfolder"] = item["name"]
                        results.append(sf)
            page_token = resp.get("nextPageToken")
            if not page_token:
                break
        return results

    def download_file_bytes(self, drive_file_id: str) -> bytes:
        """
        Streams file bytes server-side using private backend credentials.
        NEVER redirects to Google Drive and NEVER returns a Google URL.
        """
        from googleapiclient.http import MediaIoBaseDownload

        service = self._build_client()
        request = service.files().get_media(fileId=drive_file_id)
        buffer = io.BytesIO()
        downloader = MediaIoBaseDownload(buffer, request)
        done = False
        while not done:
            _, done = downloader.next_chunk()
        return buffer.getvalue()

    def ensure_folder_hierarchy(self, folder_parts: list[str], root_folder_id: str | None = None) -> str:
        """
        Ensures the nested folder hierarchy exists under the private root Drive folder:
        JNANASIRI STUDY MATERIALS / 10TH STANDARD / <MEDIUM> MEDIUM / <Subject>
        Returns ONLY the target internal folder ID (never returned to students).
        """
        service = self._build_client()
        parent_id = root_folder_id or self.settings.GOOGLE_DRIVE_FOLDER_ID
        if not parent_id:
            raise HTTPException(status_code=503, detail="Google Drive folder is not configured.")

        for name in folder_parts:
            safe_name = name.replace("'", "\\'")
            q = (
                f"name = '{safe_name}' and '{parent_id}' in parents and "
                "mimeType = 'application/vnd.google-apps.folder' and trashed = false"
            )
            resp = service.files().list(q=q, fields="files(id, name)", pageSize=5).execute()
            existing = resp.get("files", [])
            if existing:
                parent_id = existing[0]["id"]
            else:
                created = (
                    service.files()
                    .create(
                        body={
                            "name": name,
                            "mimeType": "application/vnd.google-apps.folder",
                            "parents": [parent_id],
                        },
                        fields="id",
                    )
                    .execute()
                )
                parent_id = created["id"]
        return parent_id

    def upload_pdf_bytes(
        self,
        data: bytes,
        filename: str,
        folder_parts: list[str],
    ) -> str:
        """
        Uploads a PDF directly into the organized private Drive folder tree.
        Returns internal Drive file ID ONLY for backend database storage (NEVER exposed to students).
        """
        from googleapiclient.http import MediaIoBaseUpload

        service = self._build_client()
        target_folder_id = self.ensure_folder_hierarchy(folder_parts)
        media = MediaIoBaseUpload(io.BytesIO(data), mimetype="application/pdf", resumable=True)
        uploaded = (
            service.files()
            .create(
                body={"name": filename, "parents": [target_folder_id]},
                media_body=media,
                fields="id",
            )
            .execute()
        )
        return uploaded["id"]

    def delete_drive_file(self, drive_file_id: str | None) -> None:
        if not drive_file_id or not self.settings.drive_is_configured:
            return
        try:
            service = self._build_client()
            service.files().delete(fileId=drive_file_id).execute()
        except Exception:
            pass


drive_service = GoogleDriveService()
