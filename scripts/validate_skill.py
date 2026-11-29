#!/usr/bin/env python3
"""Offline checks for this repository's skill and simple metadata conventions.

Requires Python 3.11+. This is not a general YAML parser or a security scanner.
Python examples are parsed for syntax only; no examples or URLs are executed.
"""

import argparse
import ast
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urlsplit
import xml.etree.ElementTree as ET

NAME = "fastapi-best-practices"
INTERFACE = {"display_name", "short_description", "default_prompt", "icon_small", "icon_large", "brand_color"}
EXCLUDED = {".git", ".cache", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".venv", "node_modules", ".DS_Store"}
INTERNAL = re.compile(r"/(?:home/[^/\s]+|root)/\.codex/|/workspace/scratch/|\bskill-[0-9a-f]{24,}\b|skill://|oai-library://|file-inline-libfile_", re.I)
LINK = re.compile(r"!?\[[^\]\n]*\]\(\s*(<[^>\n]+>|(?:\\.|[^\s()])+(?:\((?:\\.|[^\s()])*\)(?:\\.|[^\s()])*)*)")
REFERENCE = re.compile(r"^\s{0,3}\[[^\]\n]+\]:\s*(<[^>\n]+>|\S+)", re.M)


def validate(root: Path) -> tuple[list[str], int, int]:
    errors: list[str] = []
    texts: dict[Path, str] = {}
    file_count = snippets = 0

    def error(path: Path, message: str) -> None:
        label = str(path.relative_to(root)) if path.is_relative_to(root) else str(path)
        errors.append(f"{label}: {message}")

    def local_file(target: str, origin: Path, base: Path, external_ok: bool = True) -> None:
        target = target.removeprefix("<").removesuffix(">")
        if target.startswith(("#", "//")):
            if not external_ok:
                error(origin, "icon must reference a local file")
            return
        if re.match(r"^[A-Za-z]:[\\/]", target):
            error(origin, "absolute local link is not portable")
            return
        try:
            url = urlsplit(target)
            if url.scheme and url.scheme.lower() != "file":
                if not external_ok:
                    error(origin, "icon must reference a local file")
                return
            path = Path(unquote(re.sub(r"\\([()\[\] ])", r"\1", url.path)))
            resolved = (base / path).resolve()
            if url.scheme == "file" or path.is_absolute() or not resolved.is_relative_to(root):
                error(origin, f"local link escapes the skill directory: {target}")
            elif not resolved.is_file():
                error(origin, f"linked file does not exist: {target}")
        except (ValueError, OSError, RuntimeError) as exc:
            error(origin, f"invalid local link ({type(exc).__name__}): {target}")

    def fields(rows: list[tuple[int, str]], path: Path, indent: int, allowed: set[str]) -> dict[str, str]:
        found: dict[str, str] = {}
        for number, line in rows:
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            match = re.fullmatch(" " * indent + r"([a-z_]+):[ \t]*(.*)", line)
            if not match:
                error(path, f"line {number}: expected a simple, one-line metadata field")
                continue
            key, value = match.groups()
            value = value.strip()
            if key not in allowed or key in found:
                error(path, f"line {number}: unknown or duplicate field {key}")
                continue
            try:
                if value.startswith('"'):
                    value = json.loads(value)
                elif value.startswith("'"):
                    if not re.fullmatch(r"'(?:[^']|'')*'", value):
                        raise ValueError
                    value = value[1:-1].replace("''", "'")
                elif not value or value[0] in "|>&*![{#" or value in {"null", "~", "true", "false"}:
                    raise ValueError
                if not isinstance(value, str) or not value.strip():
                    raise ValueError
            except (ValueError, TypeError):
                error(path, f"line {number}: {key} must be a nonempty single-line string")
                continue
            found[key] = value
        return found

    if not root.is_dir():
        return [f"{root}: skill directory does not exist"], 0, 0
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            error(path, "symbolic links are not included in this distributable")
            continue
        if any(part in EXCLUDED for part in path.relative_to(root).parts):
            if path.name in EXCLUDED:
                error(path, "local state or cache must not be distributed")
            continue
        if path.name == ".env" or (path.name.startswith(".env.") and path.suffix not in {".example", ".sample", ".template"}):
            error(path, "real environment files must not be distributed")
            continue
        if not path.is_file():
            continue
        file_count += 1
        if path.suffix in {".pyc", ".pyo"}:
            error(path, "compiled Python cache must not be distributed")
        if path.suffix.lower() not in {".md", ".yaml", ".yml", ".svg", ".py", ".txt", ".json"}:
            continue
        try:
            texts[path] = path.read_text(encoding="utf-8")
        except (UnicodeError, OSError) as exc:
            error(path, f"cannot read UTF-8 text ({type(exc).__name__})")
            continue
        for number, line in enumerate(texts[path].splitlines(), 1):
            if INTERNAL.search(line):
                error(path, f"line {number}: installation path or internal resource identifier")
        if path.suffix.lower() == ".svg":
            try:
                if ET.fromstring(texts[path]).tag.rsplit("}", 1)[-1] != "svg":
                    raise ValueError("root element is not svg")
            except (ET.ParseError, ValueError) as exc:
                error(path, f"invalid SVG XML: {exc}")

    main = root / "SKILL.md"
    agent = root / "agents/openai.yaml"
    for required in (main, agent):
        if required not in texts:
            error(required, "required readable text file is missing")
    if main in texts:
        lines = texts[main].splitlines()
        if len(lines) >= 500:
            error(main, "main instructions must contain fewer than 500 lines")
        if not lines or lines[0] != "---" or "---" not in lines[1:]:
            error(main, "missing opening or closing front matter delimiter")
        else:
            end = lines.index("---", 1)
            metadata = fields(list(enumerate(lines[1:end], 2)), main, 0, {"name", "description"})
            if set(metadata) != {"name", "description"}:
                error(main, "front matter requires exactly name and description")
            if metadata.get("name") != NAME:
                error(main, f"skill name must be {NAME}")
    if agent in texts:
        rows = list(enumerate(texts[agent].splitlines(), 1))
        starts = [index for index, (_, line) in enumerate(rows) if line == "interface:"]
        if len(starts) != 1:
            error(agent, "expected exactly one interface mapping")
        else:
            block = []
            for row in rows[starts[0] + 1:]:
                if row[1] and not row[1][0].isspace() and not row[1].startswith("#"):
                    break
                block.append(row)
            interface = fields(block, agent, 2, INTERFACE)
            for key in {"display_name", "short_description", "default_prompt", "icon_small", "icon_large"} - interface.keys():
                error(agent, f"missing interface field {key}")
            if "short_description" in interface and not 25 <= len(interface["short_description"]) <= 64:
                error(agent, "short_description must contain 25–64 characters")
            if not re.search(re.escape("$" + NAME) + r"(?![a-z0-9-])", interface.get("default_prompt", "")):
                error(agent, f"default_prompt must mention ${NAME}")
            for key in ("icon_small", "icon_large"):
                if key in interface:
                    local_file(interface[key], agent, root, external_ok=False)

    for path, content in texts.items():
        if path.suffix.lower() != ".md":
            continue
        visible, code = [], []
        fence = language = ""
        start = 0
        for number, line in enumerate(content.splitlines(), 1):
            if fence:
                if re.fullmatch(r" {0,3}" + re.escape(fence[0]) + "{" + str(len(fence)) + r",}\s*", line):
                    if language in {"python", "py", "python3"}:
                        snippets += 1
                        try:
                            ast.parse("\n".join(code), filename=str(path))
                        except SyntaxError as exc:
                            error(path, f"Python fence at line {start}, line {start + (exc.lineno or 1)}: {exc.msg}")
                    fence = ""
                else:
                    code.append(line)
                continue
            opening = re.match(r" {0,3}(`{3,}|~{3,})\s*(\S*)", line)
            if opening:
                fence, language = opening.groups()
                language, code, start = language.lower(), [], number
            else:
                visible.append(line)
        if fence:
            error(path, f"unclosed code fence at line {start}")
        prose = "\n".join(visible)
        for pattern in (LINK, REFERENCE):
            for match in pattern.finditer(prose):
                local_file(match.group(1), path, path.parent)
    return errors, file_count, snippets


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skill-dir", type=Path, default=Path(__file__).resolve().parents[1] / "skills" / NAME)
    args = parser.parse_args()
    errors, files, snippets = validate(args.skill_dir.resolve())
    for message in errors:
        print(f"ERROR {message}", file=sys.stderr)
    if errors:
        print(f"ERROR validation failed: {len(errors)} issue(s).", file=sys.stderr)
        return 1
    print(f"PASS {NAME}: {files} files; metadata, local links, SVG XML and {snippets} Python snippets checked.")
    print("PASS offline structural checks only; snippets were not executed and external URLs were not fetched.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
