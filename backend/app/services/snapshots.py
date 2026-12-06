"""用例内容快照 —— 「批次引用用例」而不复制正文的前提。

见 `docs/解决方案-测试执行闭环.md` §3.3。

文档时代的「复制 → 改名」本质是在手工做快照，错的不是快照本身，
而是**快照成了唯一副本** —— 于是只能在「改副本丢源头」和「改源头副本过期」里二选一。

这里的做法：批次引用用例，建批次时自动落一份快照 + 修订号，与源头解耦。
三件事于是同时成立：改用例只改一处；历史批次仍能还原当时测的正文；
执行页根本没有正文可改，从结构上杜绝「改在执行的副本上」。
"""

from sqlalchemy.orm import Session

from app.models import Case, FieldDef, NodeFieldValue


def case_body(db: Session, case: Case) -> dict:
    """按字段 key 取用例正文，跳过系统字段（创建/更新时间）。

    动态从 FieldDef 取，而不是硬编码字段清单 —— 以后加字段不用改这里。
    """
    keys = {
        f.id: f.key
        for f in db.query(FieldDef).filter(FieldDef.type != "system_datetime").all()
    }
    rows = (
        db.query(NodeFieldValue)
        .filter(
            NodeFieldValue.entity_type == "case",
            NodeFieldValue.entity_id == case.id,
        )
        .all()
    )
    out: dict = {}
    for r in rows:
        key = keys.get(r.field_id)
        if not key:
            continue
        # 空值不入快照：快照是用来「还原当时测的是什么」的，一堆空键只会噪音
        if r.value in (None, "", []):
            continue
        out[key] = r.value
    return out


def case_snapshot(db: Session, case: Case) -> dict:
    return {
        "code": case.code,
        "name": case.name,
        "revision": case.revision or 1,
        "fields": case_body(db, case),
    }


def bump_revision(case: Case | None) -> int | None:
    """用例正文变更 → 修订号 +1。

    修订号是「快照与当前是否一致」的判据：批次快照记下当时的值，
    若当前 revision 更大，就说明这条用例在测完之后被改过 ——
    此时历史批次的结论仍然有效，但它对应的正文是快照里那份，不是现在这份。
    """
    if case is None:
        return None
    case.revision = (case.revision or 1) + 1
    return case.revision
