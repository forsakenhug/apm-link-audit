"""Find broken local Markdown links in installed APM agent and skill documents."""
import argparse
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import quote, unquote, urlsplit

DEPLOYED = (".opencode/agents", ".github/agents", ".agents/skills")
INLINE = re.compile(r"(?<!\\)\[[^\]\n]+\]\(\s*(?:<([^>\n]+)>|([^\s()]+))(?:\s+[\"'][^\n]*?[\"'])?\s*\)")
FENCE = re.compile(r"^[ \t]{0,3}(\x60{3,}|~{3,})(.*)$")
CODE = re.compile(r"(\x60+).*?\1")
HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)


def relative(path, base):
    return path.relative_to(base).as_posix()


def read_links(text):
    text = HTML_COMMENT.sub(lambda m: "\n" * m[0].count("\n"), text)
    fence = None
    for number, line in enumerate(text.splitlines(), 1):
        marker = FENCE.match(line)
        if fence:
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = None
            continue
        if marker:
            fence = marker[1]
            continue
        if line.startswith(("    ", "\t")):
            continue
        for match in INLINE.finditer(CODE.sub("", line)):
            yield number, match[1] or match[2]


def walk_markdown(root, folders):
    seen = set()
    for folder in folders:
        if not folder.resolve().is_relative_to(root):
            raise ValueError(f"scan path escapes workspace: {folder}")
        for candidate in sorted(folder.rglob("*.md")):
            if candidate.is_file() and candidate.resolve().is_relative_to(root) and candidate not in seen:
                seen.add(candidate)
                yield candidate


def context_index(root):
    index = {}
    modules = root / "apm_modules"
    if not modules.resolve().is_relative_to(root):
        raise ValueError("apm_modules escapes workspace")
    folders = [p for p in modules.glob("*/*/.apm/context") if p.resolve().is_relative_to(root)]
    for candidate in walk_markdown(root, folders):
        index.setdefault(candidate.name, []).append(candidate)
    return index


def audit(root, folders):
    documents = list(walk_markdown(root, folders))
    candidates = context_index(root)
    rows = []
    checked = 0
    for document in documents:
        for line, target in read_links(document.read_text(encoding="utf-8-sig")):
            if target.startswith(("//", "#", "?")):
                continue
            url = urlsplit(target)
            if url.scheme or url.netloc:
                continue
            path = unquote(url.path)
            if not path:
                continue
            checked += 1
            linked = (document.parent / path).resolve()
            if path.startswith(("/", "\\")) or "\\" in path or not linked.is_relative_to(root):
                status = "outside-workspace"
                matches = []
            elif linked.exists():
                continue
            else:
                matches = candidates.get(path, []) if "/" not in path else []
                status = ("unique-context-match" if len(matches) == 1 else
                          "ambiguous-context-match" if matches else "missing")
            row = {
                "file": relative(document, root), "line": line, "target": target,
                "status": status, "candidates": [relative(p, root) for p in matches],
            }
            if len(matches) == 1:
                rel = Path(os.path.relpath(matches[0], document.parent)).as_posix()
                suffix = ("?" + url.query if url.query else "") + ("#" + url.fragment if url.fragment else "")
                row["suggested_target"] = quote(rel) + suffix
            rows.append(row)
    return {"files": len(documents), "links": checked, "findings": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=Path.cwd(),
                        help="APM installation workspace (default: current directory)")
    parser.add_argument("--scan", action="append", type=Path, metavar="DIR",
                        help="repeat to check custom directories within the workspace")
    parser.add_argument("--json", action="store_true", help="print a JSON report")
    args = parser.parse_args()
    try:
        root = args.root.resolve(strict=True)
        folders = [root / folder for folder in (args.scan or DEPLOYED)]
        if args.scan and any(not folder.is_dir() for folder in folders):
            raise ValueError("--scan requires an existing directory")
        report = audit(root, folders)
        if not report["files"]:
            raise ValueError("no installed Markdown documents found")
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"apm-link-audit: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for row in report["findings"]:
            print(f'{row["file"]}:{row["line"]}: {row["status"]}: {row["target"]}')
            for candidate in row["candidates"]:
                print(f"  candidate: {candidate}")
            if "suggested_target" in row:
                print(f'  suggested target: {row["suggested_target"]}')
        print(f'{report["files"]} document(s), {report["links"]} local link(s), '
              f'{len(report["findings"])} broken link(s)')
    return int(bool(report["findings"]))


if __name__ == "__main__":
    raise SystemExit(main())
