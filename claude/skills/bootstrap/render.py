"""Bootstrap skill render engine.

The single source of truth for Step 3. Skill instructions tell other Claude
instances to *call* this script — not to reimplement its logic. This keeps
behavior reproducible across sessions.

Usage:
  python render.py --stack python --name my-proj --target /path/to/empty/dir

Behavior:
  - Refuses to run if target is non-empty (whitelisted entries OK).
  - Files matching `*.tmpl` get placeholder substitution and `.tmpl` stripped.
  - All other files copy verbatim (hook .py, README templates, etc.).
  - Stack profile's `skeleton:` entries become additional rendered files.
  - Does NOT run git init, does NOT install deps, does NOT touch ~/.claude/.

Stdlib only — depends on a tiny vendored YAML subset for stack_profiles.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).parent
TEMPLATES_DIR = SKILL_DIR / "templates"
STACK_DIR = SKILL_DIR / "stack_profiles"

EMPTY_DIR_WHITELIST = {
    ".git",
    ".gitignore",
    "README.md",
    "LICENSE",
    ".vscode",
    ".idea",
    ".DS_Store",
    # .claude/ may already exist (user-level skills, settings overrides, or
    # this bootstrap skill itself living at .claude/skills/bootstrap/).
    # Per-file conflicts inside .claude/ are still caught at write time.
    ".claude",
}


# --- tiny YAML reader (handles only what stack_profiles need) ------------


def _parse_yaml(text: str) -> dict:
    """Subset YAML: scalars, quoted strings, lists of strings, block scalars,
    nested mappings up to 2 levels. NOT a general YAML parser."""
    root: dict = {}
    stack: list[tuple[int, object]] = [(-1, root)]
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        raw = lines[i]
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            i += 1
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        while stack and indent <= stack[-1][0]:
            stack.pop()
        parent = stack[-1][1] if stack else root

        # list item
        if stripped.startswith("- "):
            item_text = stripped[2:].strip()
            if isinstance(parent, list):
                if ":" in item_text and not item_text.startswith('"'):
                    # list of mappings
                    k, _, v = item_text.partition(":")
                    item: dict = {k.strip(): _scalar(v.strip())}
                    parent.append(item)
                    stack.append((indent, item))
                else:
                    parent.append(_scalar(item_text))
            i += 1
            continue

        # mapping line
        if ":" in stripped:
            key, _, val = stripped.partition(":")
            key = key.strip()
            val = val.strip()
            if not val:
                # nested block follows — peek next non-empty
                j = i + 1
                while j < len(lines) and not lines[j].strip():
                    j += 1
                if j < len(lines) and lines[j].lstrip().startswith("- "):
                    parent[key] = []
                    stack.append((indent, parent[key]))
                else:
                    parent[key] = {}
                    stack.append((indent, parent[key]))
                i += 1
                continue
            if val == "|":
                # block scalar
                j = i + 1
                block_lines = []
                block_indent = None
                while j < len(lines):
                    bl = lines[j]
                    if not bl.strip():
                        block_lines.append("")
                        j += 1
                        continue
                    bi = len(bl) - len(bl.lstrip(" "))
                    if block_indent is None:
                        if bi <= indent:
                            break
                        block_indent = bi
                    if bi < block_indent:
                        break
                    block_lines.append(bl[block_indent:])
                    j += 1
                parent[key] = "\n".join(block_lines) + ("\n" if block_lines else "")
                i = j
                continue
            parent[key] = _scalar(val)
            i += 1
            continue
        i += 1
    return root


def _scalar(s: str):
    if s.startswith('"') and s.endswith('"'):
        return s[1:-1]
    if s.startswith("'") and s.endswith("'"):
        return s[1:-1]
    return s


# --- core rendering ------------------------------------------------------


class RenderError(Exception):
    pass


def check_empty_target(target: Path) -> None:
    if not target.exists():
        target.mkdir(parents=True)
        return
    if not target.is_dir():
        raise RenderError(f"target is not a directory: {target}")
    intruders = [p.name for p in target.iterdir() if p.name not in EMPTY_DIR_WHITELIST]
    if intruders:
        raise RenderError(
            f"target {target} is not empty. Found non-whitelisted entries: {intruders}\n"
            f"Bootstrap requires an empty (or near-empty) directory. Whitelist: {sorted(EMPTY_DIR_WHITELIST)}"
        )


def build_context(profile: dict, project_name: str) -> dict[str, str]:
    """Map stack_profile fields to the placeholder set used in .tmpl files."""
    ctx: dict[str, str] = {
        "PROJECT_NAME": project_name,
        "LANGUAGE": str(profile.get("language", "")),
        "LANG_VERSION": str(profile.get("lang_version", "")),
        "PKG_MANAGER": str(profile.get("pkg_manager", "")),
        "TEST_FRAMEWORK": str(profile.get("test_framework", "")),
        "TEST_CMD": str(profile.get("test_cmd", "")),
        "FORMAT_CMD": str(profile.get("format_cmd", "")),
        "LINT_CMD": str(profile.get("lint_cmd", "")),
        "TYPECHECK_CMD": str(profile.get("typecheck_cmd", "")),
        "PKG_INIT_CMD": str(profile.get("pkg_init_cmd", "")),
        "PKG_INSTALL_CMD": str(profile.get("pkg_install_cmd", "")),
        "HOOK_RUNNER": str(profile.get("hook_runner", "")),
    }
    # Pattern lists go in as JSON arrays so hooks_config.json.tmpl yields valid JSON.
    src = profile.get("src_pattern", [])
    test = profile.get("test_pattern", [])
    exempt = profile.get("tdd_exempt_patterns", [])
    fmt_ext = profile.get("format_extensions", [".py"])
    ctx["SRC_PATTERN_JSON"] = json.dumps(src if isinstance(src, list) else [src])
    ctx["TEST_PATTERN_JSON"] = json.dumps(test if isinstance(test, list) else [test])
    ctx["TDD_EXEMPT_JSON"] = json.dumps(exempt if isinstance(exempt, list) else [exempt])
    ctx["FORMAT_EXTENSIONS_JSON"] = json.dumps(fmt_ext if isinstance(fmt_ext, list) else [fmt_ext])
    return ctx


PLACEHOLDER_RE = re.compile(r"\{\{(\w+)\}\}")


def render_text(text: str, ctx: dict[str, str]) -> str:
    def sub(m: re.Match[str]) -> str:
        key = m.group(1)
        if key not in ctx:
            raise RenderError(f"unknown placeholder {{{{{key}}}}}")
        return ctx[key]

    return PLACEHOLDER_RE.sub(sub, text)


EXCLUDE_PARTS = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
EXCLUDE_SUFFIXES = {".pyc", ".pyo"}


def _ensure_no_overwrite(out_path: Path) -> None:
    if out_path.exists():
        raise RenderError(
            f"refusing to overwrite existing file: {out_path}\n"
            f"  bootstrap never overwrites — remove the file first if you intend to replace it"
        )


def render_tree(src: Path, dst: Path, ctx: dict[str, str]) -> int:
    """Walk src recursively. *.tmpl → render + strip suffix; others → verbatim copy.
    Returns number of files written. Raises RenderError on any per-file conflict."""
    written = 0
    for path in src.rglob("*"):
        if not path.is_file():
            continue
        if any(part in EXCLUDE_PARTS for part in path.parts):
            continue
        if path.suffix in EXCLUDE_SUFFIXES:
            continue
        rel = path.relative_to(src)
        out_path = dst / rel
        if path.suffix == ".tmpl":
            out_path = out_path.with_suffix("")  # strip .tmpl
        _ensure_no_overwrite(out_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        if path.suffix == ".tmpl":
            text = path.read_text(encoding="utf-8")
            out_path.write_text(render_text(text, ctx), encoding="utf-8")
        else:
            shutil.copy2(path, out_path)
        written += 1
    return written


def render_skeleton(profile: dict, dst: Path, ctx: dict[str, str]) -> int:
    written = 0
    for entry in profile.get("skeleton", []):
        rel = entry["path"]
        content = entry.get("content", "")
        out = dst / rel
        _ensure_no_overwrite(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render_text(content, ctx), encoding="utf-8")
        written += 1
    return written


def main() -> None:
    ap = argparse.ArgumentParser(description="Bootstrap skill render engine")
    ap.add_argument("--stack", required=True, help="stack profile name (e.g. python)")
    ap.add_argument("--name", required=True, help="project name")
    ap.add_argument("--target", required=True, help="target directory")
    args = ap.parse_args()

    target = Path(args.target).resolve()
    profile_path = STACK_DIR / f"{args.stack}.yaml"

    if not profile_path.exists():
        avail = [p.stem for p in STACK_DIR.glob("*.yaml")]
        print(f"ERROR: stack profile not found: {profile_path}", file=sys.stderr)
        print(f"  available: {avail}", file=sys.stderr)
        sys.exit(2)

    try:
        profile = _parse_yaml(profile_path.read_text(encoding="utf-8"))
        check_empty_target(target)
        ctx = build_context(profile, args.name)
        n_tmpl = render_tree(TEMPLATES_DIR, target, ctx)
        n_skel = render_skeleton(profile, target, ctx)
    except RenderError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(2)

    print(f"OK: rendered {n_tmpl} template files + {n_skel} skeleton entries → {target}")


if __name__ == "__main__":
    main()
