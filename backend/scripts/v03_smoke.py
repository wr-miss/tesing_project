import json, urllib.request, urllib.error, subprocess, sys
from pathlib import Path

BASE = "http://127.0.0.1:8000"

def req(method, path, body=None):
    data = None if body is None else json.dumps(body).encode()
    r = urllib.request.Request(BASE + path, data=data, method=method)
    if body is not None:
        r.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(r, timeout=8) as resp:
            raw = resp.read().decode()
            return resp.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        raw = e.read().decode()
        try:
            payload = json.loads(raw) if raw else None
        except Exception:
            payload = raw
        return e.code, payload

print("===PYTEST===")
p = subprocess.run(
    [sys.executable, "-m", "pytest", "tests", "-q", "--tb=line"],
    cwd=r"F:\test_projects\backend",
    capture_output=True,
    text=True,
)
print((p.stdout or "")[-1000:])
print("exit", p.returncode)

print("===API===")
print("health", req("GET", "/health"))
_, projects = req("GET", "/projects")
proj = projects[0]
_, reqs = req("GET", f"/projects/{proj['id']}/requirements")
r = reqs[0]
print("requirement", r["id"])

_, cases = req("GET", f"/requirements/{r['id']}/cases?page=1&pageSize=10")
print("cases_meta", {k: cases.get(k) for k in ("total", "page", "pageSize")} if isinstance(cases, dict) else cases)
if isinstance(cases, dict) and cases.get("items"):
    item = cases["items"][0]
    print("case_item_keys", sorted(item.keys()))
    print("existing_code", item.get("code") or item.get("caseCode"))

st, scene = req("POST", f"/requirements/{r['id']}/scenes", {"name": "v03场景B"})
print("scene", st, scene if not isinstance(scene, dict) else {k: scene.get(k) for k in ("id", "code", "name")})
st, cp = req("POST", f"/scenes/{scene['id']}/checkpoints", {"name": "v03验证点B"})
print("cp", st, cp if not isinstance(cp, dict) else cp.get("id"))
st, case = req("POST", f"/checkpoints/{cp['id']}/cases", {"name": "v03用例B"})
print("case_create", st, case if not isinstance(case, dict) else {k: case.get(k) for k in ("id", "code", "name")})
if isinstance(case, dict):
    st2, patched = req("PATCH", f"/cases/{case['id']}", {"code": "HACK-999", "name": "v03用例B"})
    print("patch_case_code", st2, patched if not isinstance(patched, dict) else {k: patched.get(k) for k in ("id", "code", "name")})

print("===FE===")
src = Path(r"F:\test_projects\frontend\src")
files = list(src.rglob("*.tsx")) + list(src.rglob("*.ts")) + list(src.rglob("*.css"))
text = "\n".join(p.read_text(encoding="utf-8") for p in files)
checks = {
    "case_code_display": ("case-" in text) or ("caseCode" in text),
    "Drawer": "Drawer" in text,
    "Tooltip_or_Popover": ("Tooltip" in text) or ("Popover" in text),
    "pageSize": "pageSize" in text,
    "sticky_or_bottom": ("sticky" in text) or ("bottom: 0" in text) or ("bottom:0" in text),
}
for k, v in checks.items():
    print(k, "PASS" if v else "FAIL")

for p in src.rglob("*.tsx"):
    t = p.read_text(encoding="utf-8")
    if "CopyOutlined" in t:
        print("COPY_FILE", p.name)
        for i, line in enumerate(t.splitlines(), 1):
            if any(x in line for x in ("CopyOutlined", "single_select", "multi_select", "canCopy", "showCopy", "copyable")):
                print(f"{i}:{line.strip()[:180]}")
