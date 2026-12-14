"""Download a user-authorized Google Drive file using official Drive API v3.

Credentials are read from the GDRIVE_SERVICE_JSON environment variable and
never written or logged. The service account must have access to that file.
"""
from __future__ import annotations
import argparse, io, json, os, re
from pathlib import Path


def download_drive_file(file_id: str, output: str, max_bytes: int = 2_000_000_000) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]{10,200}", file_id):
        raise ValueError("Invalid Drive file ID format")
    raw=os.environ.get("GDRIVE_SERVICE_JSON")
    if not raw:
        raise RuntimeError("GDRIVE_SERVICE_JSON secret is required")
    try:
        info=json.loads(raw)
        from google.oauth2.service_account import Credentials
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaIoBaseDownload
    except Exception as exc:
        raise RuntimeError("Install YouTube/Google API extras and provide valid service account JSON") from exc
    creds=Credentials.from_service_account_info(info,scopes=["https://www.googleapis.com/auth/drive.readonly"])
    service=build("drive","v3",credentials=creds,cache_discovery=False)
    metadata=service.files().get(fileId=file_id,fields="id,name,mimeType,size,trashed",supportsAllDrives=True).execute()
    if metadata.get("trashed"):
        raise ValueError("Drive file is in trash")
    mime = metadata.get("mimeType", "")
    if not mime.startswith("video/"):
        raise ValueError(f"Drive file MIME type is not video: {mime or 'unknown'}")
    size=int(metadata.get("size",0) or 0)
    if size and size>max_bytes:
        raise ValueError("Drive video exceeds configured download size cap")
    out=Path(output).expanduser().resolve()
    out.parent.mkdir(parents=True,exist_ok=True)
    request=service.files().get_media(fileId=file_id,supportsAllDrives=True)
    with out.open("wb") as fh:
        downloader=MediaIoBaseDownload(fh,request,chunksize=8*1024*1024)
        done=False; downloaded=0
        while not done:
            status,done=downloader.next_chunk()
            downloaded=fh.tell()
            if downloaded>max_bytes:
                fh.close(); out.unlink(missing_ok=True)
                raise ValueError("Drive video exceeds configured download size cap")
    if not out.is_file() or out.stat().st_size==0:
        raise RuntimeError("Drive download returned an empty file")
    return str(out)


def main(argv=None):
    p=argparse.ArgumentParser(); p.add_argument("file_id"); p.add_argument("--output",default="artifacts/source_video"); a=p.parse_args(argv); print(download_drive_file(a.file_id,a.output)); return 0
if __name__=="__main__": raise SystemExit(main())
