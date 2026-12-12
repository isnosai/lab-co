"""Compile human-reviewable sources into the documents agents see.

Lawyers review diffs of Markdown and JSON, not binary .docx. Each task keeps
its sources under authoring/<task-id>/documents/ and this builder writes the
agent-facing files into tasks/<task-id>/documents/:

    *.md          -> .docx  (pandoc)
    *.xlsx.json   -> .xlsx  (openpyxl; {"sheets": [{"name", "rows", "col_widths"?}]})
    *.eml, *.txt  -> copied verbatim

Builds are byte-reproducible (fixed zip timestamps, document properties and
entry order; entries are stored uncompressed so the bytes do not depend on the
zlib build of the Python running the builder), so CI can rebuild and fail if a
committed document drifts from its source:

    labco-build-docs            # build all
    labco-build-docs --check    # rebuild into a temp dir and compare hashes
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from . import AUTHORING_DIR, CANARY, TASKS_DIR

FIXED_ZIP_TIME = (2020, 1, 1, 0, 0, 0)
FIXED_DT = datetime(2020, 1, 1)
DOC_AUTHOR = "LAB-CO (documento sintético)"


_CORE_TIME = re.compile(rb"(<dcterms:(?:created|modified)[^>]*>)[^<]*(</dcterms:(?:created|modified)>)")


def _normalize_zip(path: Path) -> None:
    """Rewrite a zip container with fixed timestamps and stable entry order.

    Also pins the created/modified stamps in docProps/core.xml, which some
    writers (openpyxl) set to the save time regardless of the properties given.

    Entries are written with ZIP_STORED (no compression). Deflate output differs
    between zlib builds (system zlib, zlib-ng, the zlib bundled with
    uv-managed Pythons), which made identical content hash differently on
    different machines. Stored entries depend only on the content.
    """
    with zipfile.ZipFile(path) as z:
        entries = [(i.filename, z.read(i.filename)) for i in z.infolist()]
    entries = [(n, _CORE_TIME.sub(rb"\g<1>2020-01-01T00:00:00Z\g<2>", d) if n == "docProps/core.xml" else d)
               for n, d in entries]
    ct = [e for e in entries if e[0] == "[Content_Types].xml"]
    rest = sorted((e for e in entries if e[0] != "[Content_Types].xml"), key=lambda e: e[0])
    tmp = path.with_suffix(path.suffix + ".tmp")
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_STORED) as z:
        for name, data in ct + rest:
            zi = zipfile.ZipInfo(name, date_time=FIXED_ZIP_TIME)
            zi.compress_type = zipfile.ZIP_STORED
            zi.external_attr = 0o644 << 16
            z.writestr(zi, data)
    tmp.replace(path)


def build_docx(src: Path, dst: Path) -> None:
    env = dict(os.environ, SOURCE_DATE_EPOCH="1577836800")
    subprocess.run(["pandoc", str(src), "-f", "markdown", "-t", "docx", "-o", str(dst)],
                   check=True, env=env)
    import docx

    d = docx.Document(str(dst))
    cp = d.core_properties
    cp.author = DOC_AUTHOR
    cp.last_modified_by = DOC_AUTHOR
    cp.comments = CANARY
    cp.created = FIXED_DT
    cp.modified = FIXED_DT
    cp.revision = 1
    d.save(str(dst))
    _normalize_zip(dst)


def build_xlsx(src: Path, dst: Path) -> None:
    import openpyxl
    from openpyxl.styles import Alignment, Font

    spec = json.loads(src.read_text(encoding="utf-8"))
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for sheet in spec["sheets"]:
        ws = wb.create_sheet(sheet["name"])
        for r, row in enumerate(sheet["rows"], start=1):
            for c, value in enumerate(row, start=1):
                cell = ws.cell(row=r, column=c, value=value)
                if r == 1 and sheet.get("header", True):
                    cell.font = Font(bold=True)
                if isinstance(value, str) and len(value) > 40:
                    cell.alignment = Alignment(wrap_text=True, vertical="top")
        for i, w in enumerate(sheet.get("col_widths", []), start=1):
            ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w
    wb.properties.creator = DOC_AUTHOR
    wb.properties.lastModifiedBy = DOC_AUTHOR
    wb.properties.description = CANARY
    wb.properties.created = FIXED_DT
    wb.properties.modified = FIXED_DT
    wb.save(str(dst))
    _normalize_zip(dst)


def build_task(authoring_task_dir: Path, out_docs: Path) -> list[Path]:
    src_docs = authoring_task_dir / "documents"
    if out_docs.exists():
        shutil.rmtree(out_docs)
    out_docs.mkdir(parents=True)
    written = []
    for src in sorted(src_docs.iterdir()):
        if src.name.endswith(".xlsx.json"):
            dst = out_docs / src.name[: -len(".json")]
            build_xlsx(src, dst)
        elif src.suffix == ".md":
            dst = out_docs / (src.stem + ".docx")
            build_docx(src, dst)
        elif src.suffix in {".eml", ".txt"}:
            dst = out_docs / src.name
            shutil.copyfile(src, dst)
        else:
            continue
        written.append(dst)
    return written


def authoring_tasks(root: Path = AUTHORING_DIR) -> list[tuple[str, Path]]:
    return [(p.parent.relative_to(root).as_posix(), p.parent) for p in sorted(root.rglob("documents")) if p.is_dir()]


def _digest(folder: Path) -> dict[str, str]:
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.iterdir()) if p.is_file()}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="verify committed documents match their sources")
    args = ap.parse_args(argv)
    if shutil.which("pandoc") is None:
        print("pandoc not found on PATH", file=sys.stderr)
        return 2
    bad = 0
    for task_id, adir in authoring_tasks():
        target = TASKS_DIR / task_id / "documents"
        if args.check:
            with tempfile.TemporaryDirectory() as tmp:
                build_task(adir, Path(tmp) / "documents")
                fresh, committed = _digest(Path(tmp) / "documents"), _digest(target) if target.exists() else {}
            if fresh != committed:
                bad += 1
                print(f"[DRIFT] {task_id}: committed documents differ from authoring sources")
                for name in sorted(set(fresh) | set(committed)):
                    if fresh.get(name) != committed.get(name):
                        print(f"   {name}")
            else:
                print(f"[ok] {task_id}")
        else:
            files = build_task(adir, target)
            print(f"[built] {task_id}: {len(files)} documents")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
