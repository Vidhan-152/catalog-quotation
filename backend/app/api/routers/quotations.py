from uuid import UUID

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.quotation import (
    LineIn,
    LineUpdate,
    QuotationCreate,
    QuotationOut,
    QuotationSummary,
    QuotationUpdate,
)
from app.services import quotation_service as service

router = APIRouter(prefix="/quotations", tags=["quotations"])

_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.post("", status_code=201, response_model=QuotationOut)
def create(body: QuotationCreate, db: Session = Depends(get_db)):
    """Make a draft quotation from products the user picked (see /orders/match)."""
    return service.create_quotation(db, body)


@router.get("", response_model=list[QuotationSummary])
def list_all(db: Session = Depends(get_db)):
    return service.list_quotations(db)


@router.get("/{quotation_id}", response_model=QuotationOut)
def read(quotation_id: UUID, db: Session = Depends(get_db)):
    return service.get_quotation(db, quotation_id)


@router.patch("/{quotation_id}", response_model=QuotationOut)
def edit(quotation_id: UUID, changes: QuotationUpdate, db: Session = Depends(get_db)):
    return service.update_quotation(db, quotation_id, changes.model_dump(exclude_unset=True))


@router.post("/{quotation_id}/lines", response_model=QuotationOut)
def add_line(quotation_id: UUID, line: LineIn, db: Session = Depends(get_db)):
    return service.add_line(db, quotation_id, line)


@router.patch("/{quotation_id}/lines/{line_id}", response_model=QuotationOut)
def edit_line(quotation_id: UUID, line_id: UUID, changes: LineUpdate, db: Session = Depends(get_db)):
    return service.update_line(db, quotation_id, line_id, changes.model_dump(exclude_unset=True))


@router.delete("/{quotation_id}/lines/{line_id}", response_model=QuotationOut)
def remove_line(quotation_id: UUID, line_id: UUID, db: Session = Depends(get_db)):
    return service.delete_line(db, quotation_id, line_id)


@router.post("/{quotation_id}/confirm", response_model=QuotationOut)
def confirm(quotation_id: UUID, db: Session = Depends(get_db)):
    return service.confirm_quotation(db, quotation_id)


@router.get("/{quotation_id}/excel")
def download_excel(quotation_id: UUID, db: Session = Depends(get_db)):
    filename, content = service.export_excel(db, quotation_id)
    return Response(
        content=content,
        media_type=_XLSX,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )