from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditLog


def write_audit(
    db: Session,
    *,
    entity_type: str,
    entity_id: int,
    action: str,
    actor: str = "system",
    before: Any = None,
    after: Any = None,
) -> None:
    db.add(
        AuditLog(
            entity_type=entity_type,
            entity_id=entity_id,
            action=action,
            actor=actor or "system",
            before=before,
            after=after,
        )
    )
