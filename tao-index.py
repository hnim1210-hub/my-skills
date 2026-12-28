#!/usr/bin/env python3
"""Tạo lại INDEX.md từ phần mô tả trong <tên>/SKILL.md. Chạy sau khi thêm/sửa/xoá skill.

Cần PyYAML: pip install pyyaml
"""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
MAX = 220


def main():
    rows = []
    for f in sorted(ROOT.glob("*/SKILL.md")):
        meta = yaml.safe_load(f.read_text(encoding="utf-8").split("\n---", 1)[0].removeprefix("---"))
        desc = " ".join(str(meta["description"]).split())
        if len(desc) > MAX:
            desc = desc[:MAX].rsplit(" ", 1)[0] + "…"
        rows.append(f"- **{f.parent.name}**: {desc}")
    head = (
        "# Mục lục kho skill\n\n"
        "File tự sinh bằng `python3 tao-index.py`, không sửa tay. Mỗi dòng: tên thư mục và công dụng.\n"
        "Tìm bằng từ khoá tiếng Anh (`grep -i`), rồi đọc `<tên>/SKILL.md` để xác nhận trước khi dùng.\n\n"
        f"Tổng: {len(rows)} skill.\n\n"
    )
    (ROOT / "INDEX.md").write_text(head + "\n".join(rows) + "\n", encoding="utf-8")
    print(f"{len(rows)} skill")


if __name__ == "__main__":
    main()
