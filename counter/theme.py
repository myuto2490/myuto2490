"""SVG をライト用とダーク用の 2 枚に分けて書き出す。
SVG の中の prefers-color-scheme は、GitHub のテーマではなく OS やブラウザの設定に従う。
そのため README では <picture> で GitHub のテーマに合わせて 2 枚を切り替える。"""
import os, re

DARK = re.compile(r"@media \(prefers-color-scheme: dark\)\{\n(.*?)\n\}\n</style>", re.S)


def split(svg):
    m = DARK.search(svg)
    if not m:
        return svg, svg
    light = svg[:m.start()] + "</style>" + svg[m.end():]
    dark = svg[:m.start()] + m.group(1) + "\n</style>" + svg[m.end():]
    return light, dark


def write_pair(folder, name, svg):
    """name.svg（ライト）と name-dark.svg（ダーク）を、内容が変わったときだけ書く。"""
    base = name[:-4]
    for fname, text in zip((name, f"{base}-dark.svg"), split(svg)):
        path = os.path.join(folder, fname)
        old = open(path).read() if os.path.exists(path) else ""
        if text != old:
            open(path, "w").write(text)
        print(f"{'updated' if text != old else 'unchanged'}: {fname}")
