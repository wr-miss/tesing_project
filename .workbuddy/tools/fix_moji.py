"""把 .py 里被双重编码的中文文案就地还原。

只改「能确定还原」的字面量；还原不出来的（数量对不上、解出来还是怪字）
一律不动，并打印出来让人工判断 —— 宁可少改，不可改错。
"""

import pathlib
import re
import shutil
import sys
import time

from scan_moji import looks_moji, try_fix

TARGETS = ["backend/app"]


def main():
    root = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(".")
    apply = "--apply" in sys.argv

    changed_files = 0
    changed_lits = 0
    unresolved = []

    for tgt in TARGETS:
        base = root / tgt
        if not base.exists():
            continue
        for f in sorted(base.rglob("*.py")):
            # 以字节进出，绝不让解码/编码顺手改写换行或 BOM：
            # 用 read_text/write_text 会把 CRLF 与 LF 来回翻译，产生整文件级别的假差异。
            raw = f.read_bytes()
            text = raw.decode("utf-8")
            lits = {m.group(1) for m in re.finditer(r'\"([^\"\n]{2,80})\"', text) if looks_moji(m.group(1))}
            if not lits:
                continue

            new_text = text
            file_hits = 0
            for s in lits:
                fixed = try_fix(s)
                if not fixed:
                    unresolved.append((f, s))
                    continue
                quoted = f'"{s}"'
                if quoted in new_text:
                    n = new_text.count(quoted)
                    new_text = new_text.replace(quoted, f'"{fixed}"')
                    file_hits += n
                    print(f"  {f.relative_to(root)}: {s}  ->  {fixed}  (x{n})")

            if new_text != text:
                changed_files += 1
                changed_lits += file_hits
                if apply:
                    bak = f.with_suffix(f.suffix + f".bak-moji-{time.strftime('%H%M%S')}")
                    shutil.copy2(f, bak)
                    f.write_bytes(new_text.encode("utf-8"))
                    print(f"  [已写回] {f.relative_to(root)}（备份 {bak.name}）")

    print()
    print(f"命中字面量 {changed_lits} 处，涉及文件 {changed_files} 个")
    if unresolved:
        print(f"未能确定还原 {len(unresolved)} 处，需人工判断：")
        for f, s in unresolved:
            print(f"  {f}: {s}")
    if not apply:
        print("（dry-run，未写盘；加 --apply 才真正修改）")
    return 0 if not unresolved else 3


if __name__ == "__main__":
    sys.exit(main())
