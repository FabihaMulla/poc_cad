"""ExportController: request an export bundle, get download links."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ...db.session import get_db
from ...domain.models import User
from ..deps import _uuid, lab_user, load_case

router = APIRouter(prefix="/exports", tags=["exports"])
ITEMS = ("all_teeth_stl", "labelled_ply", "analysis_json", "report_html")


class ExportBody(BaseModel):
    case_id: str
    items: list[str]


def _valid_item(i: str) -> bool:
    if i in ITEMS:
        return True
    if i.startswith("tooth_stl:"):
        return i.split(":", 1)[1].isdigit()
    return False


@router.post("", status_code=202)
def request_export(body: ExportBody, db: Session = Depends(get_db), user: User = Depends(lab_user)):
    from ...services import export_service
    case = load_case(body.case_id, db, user)
    if "crown_stl" in body.items:
        raise HTTPException(501, "Crown export is not part of the POC.")
    bad = [i for i in body.items if not _valid_item(i)]
    if bad or not body.items:
        raise HTTPException(422, f"Unknown export items: {', '.join(bad) or '(none)'}")
    job = export_service.request(db, user, case, body.items)
    db.commit()
    from ...services import job_queue
    job_queue.enqueue(job)
    return {"job_id": str(job.job_id), "export_id": None}


@router.get("/{export_id}")
def get_download_links(export_id: str, db: Session = Depends(get_db), user: User = Depends(lab_user)):
    from ...services import export_service
    return export_service.links(db, user, _uuid(export_id))
