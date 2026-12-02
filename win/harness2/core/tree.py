# Copyright 2026 Harness² Windows Adaptation Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""The c1..c8 component tree: read, validate, write, diff — parametrised by SurfaceSpec.

Windows adaptation notes:
    - `SurfaceSpec` is imported from `spec.py` (defined in that module and re-exported here).
    - File I/O (`read_tree`, `is_tree`, `write_tree`) is implemented; rel paths use "/" on every OS.
    - Core validation logic (`normalize_rel`, `is_allowed`) is fully implemented.
    - The edit contract is omitted-is-inherited: a proposal emits only what it changes.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from .spec import SurfaceSpec

Tree = dict[str, str]

# Scripts that are reserved by the framework and cannot be overridden.
RESERVED_SCRIPTS = frozenset({"read_doc.py", "pack.py", "unpack.py"})

# Regex pattern for valid component names: lowercase alphanumeric, underscore, hyphen.
_NAME = r"[a-z0-9][a-z0-9_\-]*"


@lru_cache(maxsize=8)
def _res(surface_name: str, skill_dir: str, plugin_dir: str | None) -> dict[str, re.Pattern]:
    """Compile regex patterns for a surface's editable paths.

    Cached by (surface_name, skill_dir, plugin_dir) to avoid recompilation.

    Args:
        surface_name: The surface identifier (e.g., "opencode", "codex").
        skill_dir: Directory name for skills.
        plugin_dir: Directory name for plugins (None = no plugins).

    Returns:
        Dictionary mapping pattern names to compiled regex objects.
    """
    sd = re.escape(skill_dir)
    out: dict[str, re.Pattern] = {
        "skill": re.compile(rf"{sd}/({_NAME})/SKILL\.md"),
        "skill_script": re.compile(rf"{sd}/{_NAME}/scripts/[A-Za-z0-9_.\-]+"),
        "subagent": re.compile(rf"sub_agents/({_NAME})/AGENT\.md"),
        "script": re.compile(r"scripts/[a-z0-9_][a-z0-9_]*\.py"),
        "script_ref": re.compile(
            rf"(?:python3?\s+)((?:{sd}/[\w\-]+/)?scripts/[\w.\-]+\.py)"
        ),
    }
    if plugin_dir is not None:
        out["plugin"] = re.compile(rf"{re.escape(plugin_dir)}/({_NAME})\.ts")
    return out


def _rx(surface: SurfaceSpec) -> dict[str, re.Pattern]:
    """Get compiled regex patterns for a surface.

    Args:
        surface: The surface specification.

    Returns:
        Dictionary of compiled regex patterns.
    """
    return _res(surface.name, surface.skill_dir, surface.plugin_dir)


def normalize_rel(rel: str) -> str:
    """Normalise a relative path, rejecting escapes before it is joined to a directory.

    Security check: rejects paths containing ".." or starting with "/".
    This prevents path traversal attacks when paths are later joined to a directory.

    Args:
        rel: Relative path string.

    Returns:
        Normalized relative path.

    Raises:
        ValueError: If the path escapes the harness directory.
    """
    r = str(rel).strip().replace("\\", "/")
    if r.startswith("/") or ".." in r.split("/"):
        raise ValueError(f"path escapes the harness: {rel!r}")
    while r.startswith("./"):
        r = r[2:]
    return r.strip("/")


def is_allowed(surface: SurfaceSpec, rel: str) -> bool:
    """Whether this path is on the editable surface. A predicate: it never raises.

    Args:
        surface: The surface specification.
        rel: Relative path to check.

    Returns:
        True if the path is on the editable surface, False otherwise.
    """
    try:
        rel = normalize_rel(rel)
    except ValueError:
        return False
    if rel in surface.always_on:
        return True
    if surface.hooks_file is not None and rel == surface.hooks_file:
        return True
    r = _rx(surface)
    if (
        r["skill"].fullmatch(rel)
        or r["skill_script"].fullmatch(rel)
        or r["subagent"].fullmatch(rel)
        or r["script"].fullmatch(rel)
    ):
        return True
    return "plugin" in r and bool(r["plugin"].fullmatch(rel))


def skill_names(surface: SurfaceSpec, tree: Tree) -> list[str]:
    """Extract skill names from a tree.

    Args:
        surface: The surface specification.
        tree: The component tree (rel -> content).

    Returns:
        Sorted list of skill names found in the tree.
    """
    rx = _rx(surface)["skill"]
    return sorted({m.group(1) for rel in tree if (m := rx.fullmatch(rel))})


def subagent_names(surface: SurfaceSpec, tree: Tree) -> list[str]:
    """Extract subagent names from a tree.

    Args:
        surface: The surface specification.
        tree: The component tree (rel -> content).

    Returns:
        Sorted list of subagent names found in the tree.
    """
    rx = _rx(surface)["subagent"]
    return sorted({m.group(1) for rel in tree if (m := rx.fullmatch(rel))})


def _stub_paths(surface: SurfaceSpec) -> frozenset[str]:
    """Get the set of stub file paths for a surface.

    Args:
        surface: The surface specification.

    Returns:
        Frozenset of stub file relative paths.
    """
    return frozenset(rel for rel, _ in surface.stubs)


# ---------------------------------------------------------------------------
# File I/O.
# ---------------------------------------------------------------------------


def read_tree(
    surface: SurfaceSpec, d: Path | str, *, rejected: list[str] | None = None
) -> Tree:
    """rel -> content for every file on the editable surface, README stubs excluded.

    Pass `rejected` to collect paths that exist on disk but are off the surface.
    Relative paths always use forward slashes, on every platform.
    """
    d = Path(d)
    out: Tree = {}
    if not d.is_dir():
        return out
    stubs = _stub_paths(surface)
    for p in sorted(d.rglob("*")):
        if not p.is_file() or "__pycache__" in p.parts:
            continue
        rel = p.relative_to(d).as_posix()
        if rel in stubs:
            continue
        if not is_allowed(surface, rel):
            if rejected is not None:
                rejected.append(rel)
            continue
        out[rel] = p.read_text(encoding="utf-8", errors="replace")
    return out


def is_tree(surface: SurfaceSpec, d: Path | str) -> bool:
    """True when `d` is a directory holding at least one always-on file."""
    d = Path(d)
    return d.is_dir() and any((d / a).is_file() for a in surface.always_on)


def write_tree(
    surface: SurfaceSpec, tree: Tree, dest: Path | str, *, stubs: bool = True
) -> Path:
    """Materialise an exact editable tree, with always-on files and optional stubs present.

    Files outside the editable surface are preserved; editable files already there are not.
    """
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    stub_set = _stub_paths(surface)
    for p in sorted(dest.rglob("*"), reverse=True):
        if not p.is_file():
            continue
        rel = p.relative_to(dest).as_posix()
        if is_allowed(surface, rel) or rel in stub_set:
            p.unlink()
    for a in surface.always_on:
        p = dest / a
        p.parent.mkdir(parents=True, exist_ok=True)
        if a not in tree and not p.exists():
            p.write_text("", encoding="utf-8")
    for rel, content in tree.items():
        p = dest / normalize_rel(rel)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    if stubs:
        for rel, body in surface.stubs:
            p = dest / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            if not p.exists():
                p.write_text(body, encoding="utf-8")
    return dest


def always_on_text(surface: SurfaceSpec, tree: Tree) -> str:
    """Get concatenated always-on text from a tree.

    Args:
        surface: The surface specification.
        tree: The component tree (rel -> content).

    Returns:
        Concatenated always-on file contents, separated by double newlines.
    """
    return "\n\n".join(tree.get(a, "") for a in surface.always_on)


def autotrigger(
    surface: SurfaceSpec, tree: Tree, *, always_on_max: int | None = None
) -> list[str]:
    """Give every skill a trigger line in always-on text; return the names repaired.

    A line that would push the body over the always-on cap is skipped instead.

    Args:
        surface: The surface specification.
        tree: The component tree (rel -> content).
        always_on_max: Optional cap override (None = use surface default).

    Returns:
        List of skill names that were repaired.
    """
    cap = surface.always_on_max if always_on_max is None else always_on_max
    body = always_on_text(surface, tree)
    fixed: list[str] = []
    for name in skill_names(surface, tree):
        if name in body:
            continue
        fm = tree.get(f"{surface.skill_dir}/{name}/SKILL.md", "")[:600]
        m = re.search(r"^description:\s*(.+)$", fm, re.M)
        desc = m.group(1).strip().rstrip(".") if m else f"the {name} workflow applies"
        line = surface.trigger_line.format(name=name, desc=desc)
        cur = tree.get(surface.autotrigger_file, "")
        if len(always_on_text(surface, tree)) + len(line) + 2 > cap:
            continue
        tree[surface.autotrigger_file] = (
            (cur.rstrip() + "\n" + line) if cur.strip() else line
        )
        body = always_on_text(surface, tree)
        fixed.append(name)
    return fixed


def check_hooks(surface: SurfaceSpec, src: str, errs: list[str]) -> None:
    """Validate the hooks file against the schema the framework dispatches.

    A malformed one never fires rather than erroring, so the shape is enforced
    where the proposer sees it.

    Args:
        surface: The surface specification.
        src: Raw JSON string of the hooks file.
        errs: List to append error messages.
    """
    hf = surface.hooks_file
    try:
        doc = json.loads(src)
    except json.JSONDecodeError as exc:
        errs.append(f"{hf} is not valid JSON: {exc}")
        return
    hooks = doc.get("hooks") if isinstance(doc, dict) else None
    if not isinstance(hooks, dict) or not hooks:
        errs.append(
            f'{hf} needs a top-level {{"hooks": {{"<Event>": [...]}}}} object'
        )
        return
    for event, entries in hooks.items():
        if event not in surface.hook_events:
            errs.append(
                f"{hf}: unknown event {event!r}; the framework dispatches "
                f"{', '.join(sorted(surface.hook_events))} (PascalCase)"
            )
            continue
        if not isinstance(entries, list):
            errs.append(f"{hf}: {event} must map to a LIST of matcher entries")
            continue
        for i, entry in enumerate(entries):
            if not isinstance(entry, dict) or not isinstance(entry.get("hooks"), list):
                errs.append(f"{hf}: {event}[{i}] needs a `hooks` list")
                continue
            for h in entry["hooks"]:
                if not isinstance(h, dict) or h.get("type") != "command":
                    errs.append(
                        f'{hf}: {event}[{i}] hook type must be "command" — '
                        f"async/prompt/agent hooks are skipped as 'not supported yet'"
                    )
                elif not str(h.get("command", "")).strip():
                    errs.append(f"{hf}: {event}[{i}] has an empty `command`")


def _py_compiles(rel: str, src: str, errs: list[str]) -> None:
    """Check if a Python source string compiles. Append errors to errs list.

    Args:
        rel: Relative path (used for error messages).
        src: Python source code string.
        errs: List to append error messages.
    """
    try:
        compile(src, rel, "exec")
    except (SyntaxError, ValueError) as exc:
        detail = (
            f"{type(exc).__name__}: {exc.msg} (line {exc.lineno})"
            if isinstance(exc, SyntaxError)
            else f"{type(exc).__name__}: {exc}"
        )
        errs.append(f"{rel} does not compile: {detail[:160]}")


def _check_skills(
    surface: SurfaceSpec, tree: Tree, body: str, errs: list[str]
) -> list[str]:
    """Append every skill-frontmatter and untriggered-skill problem; return the skill names.

    Args:
        surface: The surface specification.
        tree: The component tree (rel -> content).
        body: Concatenated always-on text.
        errs: List to append error messages.

    Returns:
        List of skill names found in the tree.
    """
    skills = skill_names(surface, tree)
    for name in skills:
        fm = tree[f"{surface.skill_dir}/{name}/SKILL.md"][:600]
        if not re.search(r"^description:\s*\S", fm, re.M):
            errs.append(
                f"{surface.skill_dir}/{name}/SKILL.md needs a `description:` in its "
                f"frontmatter, or the skill is dropped SILENTLY at load"
            )
        m_name = re.search(r"^name:\s*(\S+)\s*$", fm, re.M)
        if surface.skill_name_rule == "must_match":
            if not (m_name and m_name.group(1) == name):
                errs.append(
                    f"{surface.skill_dir}/{name}/SKILL.md needs frontmatter "
                    f"`name: {name}` matching its directory (a mismatch is dropped "
                    f"SILENTLY at load)"
                )
        elif m_name and m_name.group(1) != name:
            errs.append(
                f"{surface.skill_dir}/{name}/SKILL.md frontmatter `name: "
                f"{m_name.group(1)}` OVERRIDES the directory name at load, so every "
                f"trigger line naming `{name}` stops matching; drop the `name:` line "
                f"or make it `name: {name}`"
            )
        if name not in body:
            errs.append(
                f"skill '{name}' is never named in the always-on text, so the agent "
                f"will not know to invoke it — an untriggered skill is dead weight. "
                + surface.trigger_hint.format(name=name)
            )
    return skills


def _check_subagents(
    surface: SurfaceSpec, tree: Tree, allow_subagents: bool, errs: list[str]
) -> list[str]:
    """Append every sub-agent problem; return the sub-agent names.

    Args:
        surface: The surface specification.
        tree: The component tree (rel -> content).
        allow_subagents: Whether subagents are allowed on this deployment.
        errs: List to append error messages.

    Returns:
        List of subagent names found in the tree.
    """
    subs = subagent_names(surface, tree)
    if subs and not allow_subagents:
        errs.append(f"sub_agents are not available on this deployment: {subs}")
    for name in subs:
        fm = tree[f"sub_agents/{name}/AGENT.md"][:600]
        if surface.subagent_requires_mode and not re.search(
            r"^mode:\s*subagent\s*$", fm, re.M
        ):
            errs.append(f"sub_agents/{name}/AGENT.md needs frontmatter `mode: subagent`")
        if not re.search(r"^description:\s*\S", fm, re.M):
            errs.append(f"sub_agents/{name}/AGENT.md needs a `description:`")
    return subs


def _check_script_refs(
    surface: SurfaceSpec,
    tree: Tree,
    r: dict[str, re.Pattern],
    reserved_scripts: frozenset[str] | set[str],
    errs: list[str],
) -> None:
    """Append a problem for every script a skill or always-on file invokes but does not ship.

    Args:
        surface: The surface specification.
        tree: The component tree (rel -> content).
        r: Compiled regex patterns.
        reserved_scripts: Set of reserved script basenames.
        errs: List to append error messages.
    """
    have = {
        rel for rel in tree if r["script"].fullmatch(rel) or r["skill_script"].fullmatch(rel)
    }
    for rel, src in tree.items():
        if not (r["skill"].fullmatch(rel) or rel in surface.always_on):
            continue
        for ref in r["script_ref"].findall(src):
            if ref.rsplit("/", 1)[-1] in reserved_scripts:
                continue
            if ref not in have:
                errs.append(f"{rel} invokes `{ref}` but that file is not in the harness")


def validate(
    surface: SurfaceSpec,
    tree: Tree,
    *,
    allow_subagents: bool = True,
    always_on_max: int | None = None,
    reserved_scripts: frozenset[str] | set[str] = RESERVED_SCRIPTS,
) -> dict:
    """Validate a tree against surface rules. Raise ValueError listing every problem;
    return a census of the validated tree.

    Args:
        surface: The surface specification.
        tree: The component tree (rel -> content).
        allow_subagents: Whether subagents are allowed.
        always_on_max: Optional cap override (None = use surface default).
        reserved_scripts: Set of reserved script basenames.

    Returns:
        Dictionary with validation census (file counts, skill counts, etc.).

    Raises:
        ValueError: If any validation errors exist.
    """
    errs: list[str] = []
    r = _rx(surface)
    cap = surface.always_on_max if always_on_max is None else always_on_max
    body = always_on_text(surface, tree)

    if len(body) > cap:
        errs.append(
            f"always-on content is {len(body)} chars, over the {cap} cap; "
            f"{surface.always_on_cap_reason}"
        )
    if surface.reject_empty_always_on and not body.strip():
        errs.append(
            f"{surface.always_on[0]} is empty — it is the only always-on file on "
            f"this framework, so an empty one is a harness that does not exist"
        )

    skills = _check_skills(surface, tree, body, errs)
    subs = _check_subagents(surface, tree, allow_subagents, errs)

    for rel, src in tree.items():
        if r["script"].fullmatch(rel) or (
            surface.compile_skill_scripts
            and r["skill_script"].fullmatch(rel)
            and rel.endswith(".py")
        ):
            _py_compiles(rel, src, errs)

    if surface.hooks_file is not None and surface.hooks_file in tree:
        check_hooks(surface, tree[surface.hooks_file], errs)

    _check_script_refs(surface, tree, r, reserved_scripts, errs)

    if errs:
        raise ValueError(" | ".join(errs))
    out = {
        "always_on_chars": len(body),
        "n_files": len(tree),
        "skills": len(skills),
        "sub_agents": len(subs),
        "scripts": sum(1 for rel in tree if r["script"].fullmatch(rel)),
    }
    if surface.plugin_dir is not None:
        out["plugins"] = sum(1 for rel in tree if r["plugin"].fullmatch(rel))
    if surface.hooks_file is not None:
        out["hooks"] = 1 if surface.hooks_file in tree else 0
    return out


def diff_summary(surface: SurfaceSpec, before: Tree, after: Tree) -> dict:
    """Generate a diff summary between two trees.

    Args:
        surface: The surface specification (for always-on char calculation).
        before: Before tree (rel -> content).
        after: After tree (rel -> content).

    Returns:
        Dictionary with added, removed, modified paths and always-on char delta.
    """
    added = sorted(set(after) - set(before))
    removed = sorted(set(before) - set(after))
    modified = sorted(
        rel for rel in set(before) & set(after) if before[rel] != after[rel]
    )
    return {
        "added": added,
        "removed": removed,
        "modified": modified,
        "always_on_char_delta": (
            len(always_on_text(surface, after))
            - len(always_on_text(surface, before))
        ),
    }


def diversity(trees: dict[str, Tree]) -> dict:
    """Pairwise line-Jaccard over candidate trees, so collapse to one body is visible.

    Args:
        trees: Dictionary mapping tree names to trees.

    Returns:
        Dictionary with count, distinct count, and mean line Jaccard similarity.
    """
    names = sorted(trees)
    if len(names) < 2:
        return {"n": len(names), "n_distinct": len(names), "mean_line_jaccard": 1.0}

    def lines(t: Tree) -> set[str]:
        return {f"{rel}:{ln}" for rel, c in t.items() for ln in c.splitlines() if ln.strip()}

    sets = {n: lines(trees[n]) for n in names}
    sims: list[float] = []
    for i, a in enumerate(names):
        for b in names[i + 1 :]:
            u = sets[a] | sets[b]
            sims.append(len(sets[a] & sets[b]) / len(u) if u else 1.0)
    distinct = len({tuple(sorted(t.items())) for t in trees.values()})
    return {
        "n": len(names),
        "n_distinct": distinct,
        "mean_line_jaccard": round(sum(sims) / len(sims), 4),
    }


__all__ = [
    "Tree",
    "RESERVED_SCRIPTS",
    "SurfaceSpec",  # Re-exported from spec.py for convenience.
    "_res",
    "_rx",
    "normalize_rel",
    "is_allowed",
    "skill_names",
    "subagent_names",
    "_stub_paths",
    "read_tree",
    "is_tree",
    "write_tree",
    "always_on_text",
    "autotrigger",
    "check_hooks",
    "_py_compiles",
    "_check_skills",
    "_check_subagents",
    "_check_script_refs",
    "validate",
    "diff_summary",
    "diversity",
]
