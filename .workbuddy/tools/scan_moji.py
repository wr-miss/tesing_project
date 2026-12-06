"""扫描并还原 .py 中被双重编码（UTF-8 字节被当 GBK 解码）的中文文案。

这类乱码源自主代理写文件时的一次编码事故：正确的中文被写成了
「UTF-8 字节 → 按 GB18030 解码」得到的怪字。它们仍然是合法 UTF-8 字符，
所以文件读起来「不报错」，但用户看到的是天书。只能靠字符分布特征揪出来。
"""

import pathlib
import re
import sys

TARGETS = [
    "backend/app",
]

# 乱码高频字：这些字几乎只在「UTF-8 被当 GBK 解」的产物里连片出现
MOJI_CHARS = set(
    "鍚屼竴闇€姹備笅鍦烘櫙涓嬮獙璇佺偣鐐逛笅鐢ㄤ緥涓嶅彲閲嶅鍙兘鍦ㄥ悓闇€姹傚唴鎷栨嫿鏂囦欢鑺傜偣杞鐜鍒鎵"
    "楠岃瘉鐐瑰舰寮忚繍琛屾祴璇曡寖鍥村垹闄ゆ柊澧炴煡鐪嬮」鐩洏鐧诲綍娉ㄥ唽"
)


def looks_moji(s: str) -> bool:
    if len(s) < 3:
        return False
    hits = sum(1 for c in s if c in MOJI_CHARS)
    return hits >= 3 and hits / len(s) > 0.5


def _bytes_of(s: str) -> bytes:
    """把乱码字符串还原成原始字节。

    纯 GBK 路径够不到 U+20AC（€）—— 它对应的原始字节是 0x80，而 gb18030
    会把 € 编码成 A2E3（那是 GBK 自己的欧元，不是我们要的那个字节）。
    所以对 € 单独补一条 cp1252 映射：cp1252 的 0x80 就是 €。
    """
    buf = bytearray()
    for c in s:
        if c == "\u20ac":
            buf.append(0x80)
            continue
        try:
            buf.extend(c.encode("gb18030"))
        except Exception:
            return b""
    return bytes(buf)


def try_fix(s: str):
    for enc in ("gb18030", "gbk", "cp936"):
        try:
            out = s.encode(enc).decode("utf-8")
            if out and out != s:
                return out
        except Exception:
            continue
    # 混合路径：逐字取字节，再整体按 UTF-8 解码
    try:
        raw = _bytes_of(s)
        if raw:
            out = raw.decode("utf-8")
            if out and out != s:
                return out
    except Exception:
        pass
    return None


def main():
    root = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(".")
    total = 0
    for tgt in TARGETS:
        base = root / tgt
        if not base.exists():
            continue
        for f in sorted(base.rglob("*.py")):
            try:
                text = f.read_text(encoding="utf-8")
            except Exception as e:
                print(f"!! 读取失败 {f}: {e}")
                continue
            for m in re.finditer(r'\"([^\"\n]{2,80})\"', text):
                s = m.group(1)
                if looks_moji(s):
                    fixed = try_fix(s)
                    total += 1
                    rel = f.relative_to(root)
                    print(f"{rel}:{text[:m.start()].count(chr(10)) + 1}")
                    print(f"    乱码: {s}")
                    print(f"    还原: {fixed}")
                    print()
    print(f"共发现 {total} 处乱码文案")


if __name__ == "__main__":
    main()
