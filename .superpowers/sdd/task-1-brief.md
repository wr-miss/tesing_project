### Task 1: 鍚庣妯″瀷 + 鍏ㄥ眬瀛楁绉嶅瓙

**Files:**
- Modify: `backend/app/models.py`
- Create: `backend/app/services/columns.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_core.py`锛堝厛鍔?seed 鍐掔儫锛屾棫 `_setup` 绋嶅悗 Task 6 鍏ㄦ敼锛?
**Interfaces:**
- Produces: `FIXED_FIELD_SPECS: list[dict]`锛沗ensure_global_columns(db) -> list[FieldDef]`锛沗FieldDef.key` 鍞竴锛沗NodeFieldValue(entity_type, entity_id, field_id, value)`锛沗Scene/Checkpoint.created_at/updated_at`

- [ ] **Step 1: 鍐欏け璐ユ祴璇曪紙seed 鍚庢伆濂?13 涓浐瀹?key锛?*

鍦?`test_core.py` 椤堕儴涓存椂澧炲姞锛圱ask 6 浼氭暣鐞?`_setup`锛夛細

```python
def test_global_columns_seeded():
    from app.db import SessionLocal
    from app.services.columns import ensure_global_columns, FIXED_FIELD_SPECS
    db = SessionLocal()
    try:
        fields = ensure_global_columns(db)
        keys = [f.key for f in fields]
        assert keys == [s["key"] for s in FIXED_FIELD_SPECS]
        assert len(keys) == 13
        assert "test_code" not in keys and "娴嬭瘯缂栧彿" not in [f.name for f in fields]
    finally:
        db.close()
```

- [ ] **Step 2: 杩愯纭澶辫触**

Run: `cd f:\test_projects\backend && .\.venv\Scripts\pytest.exe tests/test_core.py::test_global_columns_seeded -v`  
Expected: FAIL锛坄columns` 妯″潡涓嶅瓨鍦級

- [ ] **Step 3: 鏀规ā鍨?*

`FieldDef`锛氬垹闄?`template_id`锛涘鍔?`hidden: bool = False`锛沗key` 鍏ㄥ眬 Unique銆? 
鍒犻櫎 `Template` 绫诲強 `Requirement.templates` 鍏崇郴銆? 
灏?`CaseFieldValue` 鏇挎崲涓猴細

```python
class NodeFieldValue(Base):
    __tablename__ = "node_field_values"
    __table_args__ = (UniqueConstraint("entity_type", "entity_id", "field_id", name="uq_node_field"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entity_type: Mapped[str] = mapped_column(String(20), nullable=False)  # scene|checkpoint|case
    entity_id: Mapped[int] = mapped_column(Integer, nullable=False)
    field_id: Mapped[int] = mapped_column(ForeignKey("field_defs.id"), nullable=False)
    value: Mapped[object | None] = mapped_column(JSON, nullable=True)

    field = relationship("FieldDef")
```

`Case.values` 鍏崇郴鏀逛负鎸夐渶鏌ヨ锛屽嬁 cascade 鎸傛棫琛ㄣ€? 
`Scene` / `Checkpoint` 澧炲姞 `created_at` / `updated_at`锛堝悓 `Case`锛宍default=utcnow`锛夈€?
- [ ] **Step 4: 瀹炵幇 `services/columns.py`**

```python
FIXED_FIELD_SPECS = [
    {"key": "precondition", "name": "鍓嶇疆鏉′欢", "type": "text", "options": None},
    {"key": "steps", "name": "娴嬭瘯姝ラ", "type": "text", "options": None},
    {"key": "expected", "name": "棰勬湡缁撴灉", "type": "text", "options": None},
    {"key": "priority", "name": "浼樺厛绾?, "type": "single", "options": ["P0", "P1", "P2", "P3"]},
    {"key": "platforms", "name": "娑夊強绔?, "type": "multi", "options": ["Web", "iOS", "Android"]},
    {"key": "versions", "name": "娑夊強鐗堟湰", "type": "multi", "options": []},
    {"key": "result", "name": "娴嬭瘯缁撴灉", "type": "single", "options": ["閫氳繃", "澶辫触", "闃诲", "鏈祴"]},
    {"key": "module", "name": "鎵€灞炴ā鍧?, "type": "single", "options": []},
    {"key": "updater", "name": "鏇存柊浜?, "type": "single", "options": []},
    {"key": "updated_at", "name": "鏇存柊鏃堕棿", "type": "system_datetime", "options": None},
    {"key": "remark", "name": "澶囨敞", "type": "text", "options": None},
    {"key": "creator", "name": "鍒涘缓浜?, "type": "single", "options": []},
    {"key": "created_at", "name": "鍒涘缓鏃堕棿", "type": "system_datetime", "options": None},
]

def wipe_legacy_templates(db: Session) -> None:
    # 鑻ヤ粛瀛樺湪鏃ц〃 templates / case_field_values锛欴ELETE 鍏ㄩ儴琛岋紱鏃犲垯 no-op
    ...

def ensure_global_columns(db: Session) -> list[FieldDef]:
    wipe_legacy_templates(db)
    existing = {f.key: f for f in db.query(FieldDef).all()}
    out = []
    for i, spec in enumerate(FIXED_FIELD_SPECS):
        f = existing.get(spec["key"])
        if not f:
            f = FieldDef(key=spec["key"], name=spec["name"], type=spec["type"],
                         options=spec["options"], sort=i, hidden=False)
            db.add(f)
        else:
            f.sort = f.sort if f.sort is not None else i
            f.name = spec["name"]  # 鍚嶇О閿佸畾涓虹郴缁熷悕
            f.type = spec["type"]
        out.append(f)
    # 鍒犻櫎涓嶅湪 FIXED 涓殑鏃?FieldDef 鍙婂叾 NodeFieldValue
    ...
    db.commit()
    return sorted(out, key=lambda x: (x.sort, x.id))
```

- [ ] **Step 5: `main.py` startup 璋冪敤 ensure锛泇ersion=`0.8.0`**

```python
@app.on_event("startup")
def startup():
    Base.metadata.create_all(bind=engine)
    from app.db import SessionLocal
    from app.services.columns import ensure_global_columns
    db = SessionLocal()
    try:
        ensure_global_columns(db)
    finally:
        db.close()
```

寮€鍙戝簱鑻?schema 涓嶅吋瀹癸細鍒犻櫎 `backend/data/app.db` 鍚庨噸鍚紙璁″垝鎵ц鏃剁収鍋氾級銆?
- [ ] **Step 6: 璺戞祴璇曢€氳繃**

Run: `.\.venv\Scripts\pytest.exe tests/test_core.py::test_global_columns_seeded -v`  
Expected: PASS

- [ ] **Step 7:锛堝彲閫夛級Commit** 鈥?浠呭綋鐢ㄦ埛瑕佹眰鏃讹細`feat(backend): global fixed columns seed`

---


