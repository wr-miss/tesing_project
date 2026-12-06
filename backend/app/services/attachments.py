"""截图附件：落盘存储 + 校验。

设计要点：
- 二进制只落盘，数据库只存元数据（见 models.Attachment）。
- 仅允许图片、限制单张大小，避免误传可执行文件把 data/uploads 变成投放点。
- 磁盘文件名用随机 uuid，不采用原始文件名：避免路径穿越（../）与同名覆盖，
  原始文件名只作为展示保留在库里。
"""

from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile

from app.config import BASE_DIR

UPLOAD_DIR = BASE_DIR / "data" / "uploads"

# 允许的扩展名 → 兜底 mime（浏览器偶尔不给 content-type）
ALLOWED_EXT = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
}

MAX_BYTES = 10 * 1024 * 1024  # 单张 10MB

# 允许挂截图的字段：备注、测试数据
ATTACHABLE_FIELD_KEYS = {"remark", "test_data"}


def ensure_upload_dir() -> Path:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    return UPLOAD_DIR


def _resolve_ext(filename: str, content_type: str | None) -> str:
    ext = Path(filename or "").suffix.lower()
    if ext in ALLOWED_EXT:
        return ext
    # 扩展名缺失/不受支持时，退回按 content-type 推断
    ct = (content_type or "").lower()
    if ct == "image/jpeg":
        return ".jpg"
    for e, m in ALLOWED_EXT.items():
        if m == ct:
            return e
    raise HTTPException(
        400, f"只支持图片文件（{'、'.join(sorted(ALLOWED_EXT))}）"
    )


async def save_image(file: UploadFile) -> tuple[str, int, str]:
    """保存上传的图片，返回 (磁盘文件名, 字节数, mime)。"""
    ensure_upload_dir()
    ext = _resolve_ext(file.filename or "", file.content_type)
    data = await file.read()
    if not data:
        raise HTTPException(400, "文件为空")
    if len(data) > MAX_BYTES:
        raise HTTPException(400, f"单张图片不能超过 {MAX_BYTES // 1024 // 1024}MB")
    stored_name = f"{uuid.uuid4().hex}{ext}"
    (UPLOAD_DIR / stored_name).write_bytes(data)
    mime = file.content_type or ALLOWED_EXT.get(ext, "application/octet-stream")
    return stored_name, len(data), mime


def delete_stored_file(stored_name: str) -> None:
    """删除磁盘文件；文件不存在或删除失败不影响数据库记录清理。"""
    if not stored_name:
        return
    # 只取 basename，杜绝 stored_name 被污染成路径后越界删除
    safe = Path(stored_name).name
    try:
        (UPLOAD_DIR / safe).unlink(missing_ok=True)
    except OSError:
        pass
