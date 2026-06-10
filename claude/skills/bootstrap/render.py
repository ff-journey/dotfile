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
    # YAML 1.1/1.2 boolean literals — without conversion, "false" is truthy
    # in Python (skeleton_skip silently flips into skip mode).
    if s in ("true", "True", "yes", "Yes"):
        return True
    if s in ("false", "False", "no", "No"):
        return False
    # Flow-style empty containers — tiny parser otherwise leaves them as the
    # literal strings "[]"/"{}". 0.10.0 dogfood bug: med-pilot Step 1 LLM
    # wrote `tdd_exempt_patterns: []` (the obvious empty-list syntax) and
    # got string "[]" in hooks_config.json → contract_driven_tdd / tdd_red_first
    # iterated characters '[' and ']'. Non-empty flow-style still unsupported
    # (use block-style); empty is the common case worth fixing.
    if s == "[]":
        return []
    if s == "{}":
        return {}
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


# 0.10 schema (spec 003): hook 子集 11 字段进 hooks_config.json，
# render-only 11 字段仅在 build_context 消费（产 CLAUDE.md/pyproject.toml 等）。
HOOK_TIER_FIELDS = (
    "name",
    "path_prefix",
    "src_pattern",
    "test_pattern",
    "test_cmd",
    "test_cwd",
    "format_cmd",
    "format_cwd",
    "format_extensions",
    "tdd_exempt_patterns",
    "contract_binding_patterns",
)


def validate_and_normalize_tiers(profile: dict) -> list[dict]:
    """Read profile['tiers']; validate + render-side default fill (KD13).
    Raises RenderError on schema violations."""
    tiers = profile.get("tiers")
    if not isinstance(tiers, list) or not tiers:
        raise RenderError(
            "stack_profile missing 'tiers' list (0.10.0 schema). "
            "0.9.3 top-level src_pattern/test_pattern/test_cmd no longer supported (KD1)."
        )

    # path_prefix uniqueness (KD9)
    prefixes = [t.get("path_prefix", "") for t in tiers]
    if len(set(prefixes)) != len(prefixes):
        raise RenderError(f"duplicate path_prefix across tiers: {prefixes} — refusing to render")
    # multi-tier 必须每 tier path_prefix 非空
    if len(tiers) > 1 and any(p == "" for p in prefixes):
        raise RenderError(
            "multi-tier (N≥2) requires every tier.path_prefix non-empty; "
            "empty prefix is reserved for N=1 退化 (project root)."
        )

    # KD13 default fill: test_cwd / format_cwd = path_prefix when missing
    LIST_FIELDS = (
        "src_pattern",
        "test_pattern",
        "tdd_exempt_patterns",
        "format_extensions",
        "contract_binding_patterns",
        "skeleton",
    )
    for t in tiers:
        if "test_cwd" not in t:
            t["test_cwd"] = t.get("path_prefix", "")
        if "format_cwd" not in t:
            t["format_cwd"] = t.get("path_prefix", "")
        # 0.10.1: type assertion for list-typed fields (med-pilot dogfood bug).
        # tiny YAML parser used to silently coerce empty `[]` to string "[]";
        # 0.10.1 _scalar now handles flow-style empty containers, but if the
        # user wrote anything unsupported (e.g. nested flow `[[a,b]]`), the
        # parser still emits a string. Catch this BEFORE it lands in
        # hooks_config.json and silently breaks hook iteration.
        for field in LIST_FIELDS:
            if field in t and not isinstance(t[field], list):
                raise RenderError(
                    f"tier {t.get('name', '?')!r}: field {field!r} must be a list, "
                    f"got {type(t[field]).__name__} ({t[field]!r}). "
                    f"Use block-style YAML lists (one '- item' per line); the "
                    f"tiny YAML parser supports only empty `[]`/`{{}}` flow-style."
                )
        # Defaults for absent fields
        t.setdefault("src_pattern", [])
        t.setdefault("test_pattern", [])
        t.setdefault("tdd_exempt_patterns", [])
        t.setdefault("format_extensions", [".py"])
        t.setdefault("contract_binding_patterns", [])
        t.setdefault("skeleton_skip", False)
        t.setdefault("skeleton", [])

    return tiers


def build_context(profile: dict, project_name: str) -> dict[str, str]:
    """Map stack_profile fields to the placeholder set used in .tmpl files.

    0.10: tier-aware. For legacy single-stack placeholders (LANGUAGE / TEST_CMD /
    pyproject etc.), pull from tiers[0] — this preserves N=1 equivalence
    (spec AC1: 1-tier render == 0.9.3 single-stack render, except whitelist).
    Multi-tier (N≥2) CLAUDE.md Tech stack section is handled in I12
    (CLAUDE.md.tmpl tier-aware Module Map subsections); for now N≥2 yields
    tier[0] placeholders + Module Map subsection scaffolding."""
    tiers = profile["tiers"]  # post-validate
    t0 = tiers[0]
    ctx: dict[str, str] = {
        "PROJECT_NAME": project_name,
        "LANGUAGE": str(t0.get("language", "")),
        "LANG_VERSION": str(t0.get("lang_version", "")),
        "PKG_MANAGER": str(t0.get("pkg_manager", "")),
        "TEST_FRAMEWORK": str(t0.get("test_framework", "")),
        "TEST_CMD": str(t0.get("test_cmd", "")),
        "FORMAT_CMD": str(t0.get("format_cmd", "")),
        "LINT_CMD": str(t0.get("lint_cmd", "")),
        "TYPECHECK_CMD": str(t0.get("typecheck_cmd", "")),
        "PKG_INIT_CMD": str(t0.get("pkg_init_cmd", "")),
        "PKG_INSTALL_CMD": str(t0.get("pkg_install_cmd", "")),
        "HOOK_RUNNER": str(t0.get("hook_runner", "")),
    }
    # Legacy single-stack placeholders for backward compat with templates that
    # have not yet been migrated to tier subsections.
    ctx["SRC_PATTERN_JSON"] = json.dumps(t0.get("src_pattern", []))
    ctx["TEST_PATTERN_JSON"] = json.dumps(t0.get("test_pattern", []))
    ctx["TDD_EXEMPT_JSON"] = json.dumps(t0.get("tdd_exempt_patterns", []))
    ctx["FORMAT_EXTENSIONS_JSON"] = json.dumps(t0.get("format_extensions", [".py"]))
    # 0.10: full tiers JSON for hooks_config.json.tmpl
    hooks_tiers = [{k: t.get(k) for k in HOOK_TIER_FIELDS} for t in tiers]
    ctx["TIERS_JSON"] = json.dumps(hooks_tiers, indent=2)
    # 0.11.0: review discipline binding (project-level, not tier-level).
    # Accept top-level `review_discipline:` in stack_profile yaml. Default
    # STRICT — safest (user must explicit downgrade). Values: STRICT|LIGHT|NONE.
    rd = profile.get("review_discipline", "STRICT")
    if rd not in ("STRICT", "LIGHT", "NONE"):
        raise RenderError(f"review_discipline must be STRICT|LIGHT|NONE, got {rd!r}")
    ctx["REVIEW_DISCIPLINE"] = rd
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
            # KD12: newline="\n" from source — Windows CRLF must not leak
            out_path.write_text(render_text(text, ctx), encoding="utf-8", newline="\n")
        else:
            # KD12: text read+write replaces shutil.copy2 to normalize newlines
            # (0.10 skeleton/templates are all text — .py/.md/.json/.toml etc.;
            # if binary skeleton is introduced later, this constraint must be
            # revisited — see plan KD12 边界声明)
            text = path.read_text(encoding="utf-8")
            out_path.write_text(text, encoding="utf-8", newline="\n")
        written += 1
    return written


def render_skeleton(profile: dict, dst: Path, ctx: dict[str, str]) -> int:
    """0.10: iterate tiers; for each tier, render skeleton under
    dst/path_prefix/. skeleton_skip=True → only .gitkeep, no skeleton entries
    (P3 + spec AC2 / AC8a)."""
    written = 0
    for tier in profile.get("tiers", []):
        prefix = tier.get("path_prefix", "")
        tier_dst = dst / prefix if prefix else dst
        if tier.get("skeleton_skip"):
            # spec AC2: java tier 等 skeleton:skip → 仅 .gitkeep
            tier_dst.mkdir(parents=True, exist_ok=True)
            gitkeep = tier_dst / ".gitkeep"
            _ensure_no_overwrite(gitkeep)
            gitkeep.write_text("", encoding="utf-8", newline="\n")
            written += 1
            continue
        for entry in tier.get("skeleton", []):
            rel = entry["path"]
            content = entry.get("content", "")
            out = tier_dst / rel
            _ensure_no_overwrite(out)
            out.parent.mkdir(parents=True, exist_ok=True)
            # KD12: newline="\n"
            out.write_text(render_text(content, ctx), encoding="utf-8", newline="\n")
            written += 1
    return written


def main() -> None:
    ap = argparse.ArgumentParser(description="Bootstrap skill render engine")
    # 0.10: --stack picks a preset (stack_profiles/<x>.yaml); --profile takes
    # an arbitrary yaml path (used by Step 1 multi-tier flow after the LLM
    # gathers N×7 answers and writes a temp yaml).
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--stack", help="stack profile preset name (e.g. python)")
    g.add_argument("--profile", help="path to a custom stack_profile yaml")
    ap.add_argument("--name", required=True, help="project name")
    ap.add_argument("--target", required=True, help="target directory")
    args = ap.parse_args()

    target = Path(args.target).resolve()
    if args.profile:
        profile_path = Path(args.profile).resolve()
    else:
        profile_path = STACK_DIR / f"{args.stack}.yaml"

    if not profile_path.exists():
        if args.profile:
            print(f"ERROR: profile yaml not found: {profile_path}", file=sys.stderr)
        else:
            avail = [p.stem for p in STACK_DIR.glob("*.yaml")]
            print(f"ERROR: stack profile not found: {profile_path}", file=sys.stderr)
            print(f"  available presets: {avail}", file=sys.stderr)
        sys.exit(2)

    try:
        profile = _parse_yaml(profile_path.read_text(encoding="utf-8"))
        validate_and_normalize_tiers(profile)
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
