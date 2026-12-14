from pathlib import Path
from uuid import UUID

from app.core.config import get_settings

def save_pdf(catalog_id : UUID, file_bytes: bytes) -> Path:
    directory = get_settings().UPLOAD_DIRECTORY
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{catalog_id}.pdf"
    handle = path.open("xb")

    try:
        with handle:
            handle.write(file_bytes)
    except BaseException:
        delete_pdf(path)
        raise

    return path

def delete_pdf(path: Path) -> None:
    path.unlink(missing_ok=True)