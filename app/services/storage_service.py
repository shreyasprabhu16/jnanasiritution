from __future__ import annotations

import hashlib
import io
import re
import uuid
from pathlib import Path

from fastapi import HTTPException
from pypdf import PdfReader

from app.config import get_settings

settings = get_settings()

ALLOWED_MIME_TYPES = {
    "application/pdf",
    "application/x-pdf",
}

# Dangerous PDF action types / keys checked ONLY in parsed PDF structure & non-stream dicts
# (never inside compressed binary image/font streams, which cause false positives like random '/JS' bytes)
_DANGEROUS_ACTION_TYPES = {"/JavaScript", "/Launch", "/SubmitForm", "/ImportData"}
_STREAM_BLOCK_RE = re.compile(rb"stream\r?\n.*?\r?\nendstream", re.DOTALL)
_RISKY_DICT_PATTERNS = (
    rb"/Launch(?![A-Za-z0-9])",
    rb"/JavaScript(?![A-Za-z0-9])",
    rb"/SubmitForm(?![A-Za-z0-9])",
    rb"/ImportData(?![A-Za-z0-9])",
    rb"/RichMedia(?![A-Za-z0-9])",
)


def _has_dangerous_pdf_action(reader: PdfReader) -> bool:
    """Safely inspects the parsed PDF catalog and page annotations for executable actions."""
    visited: set[int] = set()
    max_nodes = 2000

    def _walk(obj: object, depth: int = 0) -> bool:
        if depth > 12 or len(visited) > max_nodes or obj is None:
            return False
        oid = id(obj)
        if oid in visited:
            return False
        visited.add(oid)

        try:
            resolved = obj.get_object() if hasattr(obj, "get_object") else obj
        except Exception:
            return False

        if isinstance(resolved, dict):
            # Document-level JavaScript name tree
            if "/JavaScript" in resolved:
                return True
            if "/JS" in resolved and resolved.get("/S") == "/JavaScript":
                return True
            if str(resolved.get("/S", "")) in _DANGEROUS_ACTION_TYPES:
                return True
            if str(resolved.get("/Subtype", "")) == "/RichMedia":
                return True
            for k in ("/Names", "/OpenAction", "/AA", "/A", "/Annots", "/Kids"):
                if k in resolved and _walk(resolved[k], depth + 1):
                    return True
        elif isinstance(resolved, (list, tuple)):
            for item in resolved[:200]:
                if _walk(item, depth + 1):
                    return True
        return False

    try:
        root = reader.trailer.get("/Root")
        if _walk(root, 0):
            return True
        for page in reader.pages[:100]:
            if _walk(page, 0):
                return True
    except Exception:
        return False
    return False

_SAFE_SEGMENT_RE = re.compile(r"[^A-Za-z0-9 _-]+")


def sanitize_filename(raw_name: str | None) -> str:
    base = Path(raw_name or "material.pdf").name
    base = re.sub(r"[\x00-\x1f\x7f/\\]+", "_", base).strip()
    if not base:
        return "material.pdf"
    if not base.lower().endswith(".pdf"):
        base = f"{base}.pdf"
    return base[:200]


def sanitize_folder_segment(name: str) -> str:
    cleaned = _SAFE_SEGMENT_RE.sub("", name).strip()
    return cleaned or "General"


def build_material_folder_parts(medium: str, subject_name: str) -> list[str]:
    med_folder = "KANNADA MEDIUM" if medium == "Kannada" else "ENGLISH MEDIUM"
    return [
        "JNANASIRI STUDY MATERIALS",
        "10TH STANDARD",
        med_folder,
        sanitize_folder_segment(subject_name),
    ]


def build_material_folder_path(medium: str, subject_name: str) -> str:
    return "/".join(build_material_folder_parts(medium, subject_name))


def validate_and_scan_pdf(
    data: bytes,
    filename: str | None = None,
    mime_type: str | None = "application/pdf",
) -> tuple[str, int, int | None, str]:
    """
    Validates PDF extension, MIME type, size limit, magic bytes, structure,
    and performs basic static malicious-content scanning.
    Returns: (sanitized_filename, size_bytes, page_count, sha256_hex)
    """
    clean_name = sanitize_filename(filename)
    if filename and not filename.lower().strip().endswith(".pdf"):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file extension for '{clean_name}'. Only .pdf files are accepted.",
        )

    normalized_mime = (mime_type or "application/pdf").split(";")[0].strip().lower()
    if normalized_mime not in ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid MIME type '{normalized_mime}' for '{clean_name}'. Only PDF documents are allowed.",
        )

    max_bytes = int(settings.MAX_MATERIAL_FILE_SIZE_MB) * 1024 * 1024
    if len(data) == 0:
        raise HTTPException(status_code=400, detail=f"Uploaded file '{clean_name}' is empty.")
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=400,
            detail=f"File '{clean_name}' exceeds the {settings.MAX_MATERIAL_FILE_SIZE_MB} MB maximum size limit.",
        )
    if not data.lstrip()[:8].startswith(b"%PDF-"):
        raise HTTPException(
            status_code=400,
            detail=f"File '{clean_name}' is not a valid PDF document (invalid file header).",
        )

    # Structural PDF integrity verification
    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        page_count = len(reader.pages)
        if page_count <= 0:
            raise ValueError("PDF contains zero pages.")
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=f"File '{clean_name}' appears corrupted or unreadable as a PDF document.",
        ) from exc

    # Accurate malicious-content scan:
    # 1) Inspect parsed PDF object tree (Catalog, OpenAction, AA, Annots, Names)
    # 2) Scan non-stream dictionary/trailer bytes (stripping compressed image/font streams to avoid false positives)
    non_stream_bytes = _STREAM_BLOCK_RE.sub(b"", data)
    if _has_dangerous_pdf_action(reader) or any(re.search(pat, non_stream_bytes) for pat in _RISKY_DICT_PATTERNS):
        raise HTTPException(
            status_code=400,
            detail=f"File '{clean_name}' was rejected by security scanning (disallowed active/script content detected).",
        )

    sha256_hex = hashlib.sha256(data).hexdigest()
    return clean_name, len(data), page_count, sha256_hex


def save_private_pdf(
    data: bytes,
    mime_type: str = "application/pdf",
    *,
    filename: str | None = None,
    medium: str | None = None,
    subject_name: str | None = None,
) -> tuple[str, int, int | None]:
    """Saves a validated PDF into private backend storage (organized folder tree if medium+subject supplied)."""
    _, size_bytes, page_count, _ = validate_and_scan_pdf(data, filename=filename, mime_type=mime_type)
    file_name = f"{uuid.uuid4().hex}.pdf"

    if medium and subject_name:
        parts = build_material_folder_parts(medium, subject_name)
        rel_dir = Path(*parts)
        target_dir = (settings.storage_path / rel_dir).resolve()
        if settings.storage_path.resolve() not in target_dir.parents and target_dir != settings.storage_path.resolve():
            raise HTTPException(status_code=500, detail="Invalid storage path.")
        target_dir.mkdir(parents=True, exist_ok=True)
        target = (target_dir / file_name).resolve()
        storage_key = (rel_dir / file_name).as_posix()
    else:
        target = (settings.storage_path / file_name).resolve()
        storage_key = file_name

    if settings.storage_path.resolve() not in target.parents:
        raise HTTPException(status_code=500, detail="Invalid storage path.")
    target.write_bytes(data)
    return storage_key, size_bytes, page_count


def _resolve_safe_storage_path(storage_key: str) -> Path | None:
    if not storage_key or "\\" in storage_key or ".." in storage_key or storage_key.startswith("/"):
        return None
    target = (settings.storage_path / storage_key).resolve()
    if settings.storage_path.resolve() not in target.parents:
        return None
    return target


def read_private_file(storage_key: str) -> bytes:
    target = _resolve_safe_storage_path(storage_key)
    if target is None or not target.is_file():
        raise HTTPException(status_code=404, detail="Study material file not available.")
    return target.read_bytes()


def delete_private_file(storage_key: str | None) -> None:
    if not storage_key:
        return
    target = _resolve_safe_storage_path(storage_key)
    if target is not None and target.is_file():
        try:
            target.unlink()
        except OSError:
            pass
