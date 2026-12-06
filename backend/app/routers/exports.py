from fastapi import APIRouter, Depends
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import get_db
from app.services.excel import build_workbook, to_xlsx

router = APIRouter()


class ExportIn(BaseModel):
    requirementId: int | None = None
    projectId: int | None = None
    templateId: int | None = None
    versionId: int | None = None
    requirementIds: list[int] = Field(default_factory=list)
    sceneIds: list[int] = Field(default_factory=list)
    checkpointIds: list[int] = Field(default_factory=list)
    caseIds: list[int] = Field(default_factory=list)


def _payload(body: ExportIn, db: Session) -> dict:
    return build_workbook(
        db,
        requirement_id=body.requirementId,
        template_id=body.templateId,
        project_id=body.projectId,
        requirement_ids=body.requirementIds or None,
        scene_ids=body.sceneIds or None,
        checkpoint_ids=body.checkpointIds or None,
        case_ids=body.caseIds or None,
    )


@router.post("/exports/preview")
def preview(body: ExportIn, db: Session = Depends(get_db)):
    return _payload(body, db)


@router.post("/exports/excel")
def excel(body: ExportIn, db: Session = Depends(get_db)):
    data = to_xlsx(_payload(body, db))
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=cases.xlsx"},
    )
