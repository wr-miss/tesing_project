import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.db import get_db
from app.services.excel import build_template_sheet, to_xlsx
from app.services.import_cases import (
    OverwriteMode,
    analyze_import,
    analyze_project_multi_import,
    commit_import,
    commit_project_multi_import,
    inspect_project_import,
)

router = APIRouter()


def _parse_sheet_names(raw: str | None) -> list[str]:
    try:
        names = json.loads(raw or "[]")
        if not isinstance(names, list):
            raise ValueError("not list")
        out = [str(x) for x in names]
    except Exception as e:
        raise HTTPException(400, "sheetNames 须为 JSON 字符串数组") from e
    if not out:
        raise HTTPException(400, "请至少选择一个工作表")
    return out


def _parse_optional_int(raw: str | None) -> int | None:
    if raw is None or str(raw).strip() == "":
        return None
    try:
        return int(raw)
    except Exception as e:
        raise HTTPException(400, "groupId 须为整数或空") from e


@router.get("/requirements/{id}/imports/template")
def download_template(id: int, db: Session = Depends(get_db)):
    from app.models import Requirement

    if not db.get(Requirement, id):
        raise HTTPException(404, "requirement not found")
    data = to_xlsx(build_template_sheet(db))
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=case-import-template.xlsx"},
    )


@router.post("/requirements/{id}/imports/preview")
async def import_preview(id: int, file: UploadFile = File(...), db: Session = Depends(get_db)):
    raw = await file.read()
    if not raw:
        raise HTTPException(400, "空文件")
    return analyze_import(db, id, raw)


@router.post("/requirements/{id}/imports/commit")
async def import_commit(
    id: int,
    file: UploadFile = File(...),
    overwriteMode: OverwriteMode = Form("none"),
    overwriteCaseIds: str = Form("[]"),
    db: Session = Depends(get_db),
):
    raw = await file.read()
    if not raw:
        raise HTTPException(400, "空文件")
    try:
        ids = json.loads(overwriteCaseIds or "[]")
        if not isinstance(ids, list):
            raise ValueError("not list")
        ids = [int(x) for x in ids]
    except Exception as e:
        raise HTTPException(400, "overwriteCaseIds 须为 JSON 数字数组") from e
    if overwriteMode not in ("none", "all", "selected"):
        raise HTTPException(400, "overwriteMode 无效")
    return commit_import(db, id, raw, overwrite_mode=overwriteMode, overwrite_case_ids=ids)


@router.post("/projects/{id}/imports/inspect")
async def project_import_inspect(
    id: int, file: UploadFile = File(...), db: Session = Depends(get_db)
):
    raw = await file.read()
    if not raw:
        raise HTTPException(400, "空文件")
    return inspect_project_import(db, id, raw)


@router.post("/projects/{id}/imports/preview")
async def project_import_preview(
    id: int,
    file: UploadFile = File(...),
    sheetNames: str = Form("[]"),
    groupId: str | None = Form(None),
    newGroupName: str | None = Form(None),
    db: Session = Depends(get_db),
):
    raw = await file.read()
    if not raw:
        raise HTTPException(400, "空文件")
    names = _parse_sheet_names(sheetNames)
    gid = _parse_optional_int(groupId)
    ng = (newGroupName or "").strip() or None
    return analyze_project_multi_import(
        db, id, raw, names, group_id=gid, new_group_name=ng
    )


@router.post("/projects/{id}/imports/commit")
async def project_import_commit(
    id: int,
    file: UploadFile = File(...),
    sheetNames: str = Form("[]"),
    groupId: str | None = Form(None),
    newGroupName: str | None = Form(None),
    overwriteMode: OverwriteMode = Form("none"),
    overwriteCaseIds: str = Form("[]"),
    db: Session = Depends(get_db),
):
    raw = await file.read()
    if not raw:
        raise HTTPException(400, "空文件")
    names = _parse_sheet_names(sheetNames)
    gid = _parse_optional_int(groupId)
    ng = (newGroupName or "").strip() or None
    try:
        ids = json.loads(overwriteCaseIds or "[]")
        if not isinstance(ids, list):
            raise ValueError("not list")
        ids = [int(x) for x in ids]
    except Exception as e:
        raise HTTPException(400, "overwriteCaseIds 须为 JSON 数字数组") from e
    if overwriteMode not in ("none", "all", "selected"):
        raise HTTPException(400, "overwriteMode 无效")
    return commit_project_multi_import(
        db,
        id,
        raw,
        names,
        group_id=gid,
        new_group_name=ng,
        overwrite_mode=overwriteMode,
        overwrite_case_ids=ids,
    )
