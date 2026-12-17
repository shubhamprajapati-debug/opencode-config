#!/usr/bin/env python3
"""Central OpenCode model configuration and agent frontmatter sync tool for PR Standards Review.

Default preset (`free`) assigns verified $0 free models across every review role,
balancing top reasoning performance on functional & security review with ultra-low-latency
routing, scouting, merging, and parallel perf/refactor scans.

    python3 .opencode/model_config.py status
    python3 .opencode/model_config.py presets
    python3 .opencode/model_config.py apply
    python3 .opencode/model_config.py rotate
    python3 .opencode/model_config.py apply --preset free-muse
    python3 .opencode/model_config.py apply --preset free-gemma
    python3 .opencode/model_config.py apply --preset hybrid
    python3 .opencode/model_config.py apply --preset triad
    python3 .opencode/model_config.py apply --preset gemini
"""
import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
MODEL_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.:@-]+(?:/[A-Za-z0-9_.:@-]+)*(?:#[A-Za-z0-9_.-]+)?$")

VERIFIED_VARIANTS = {
    # OpenCode free ($0 / $0)
    "opencode/deepseek-v4.1-flash-free": ("low", "high", "max"),
    "opencode/muse-ember-1.1-free": ("minimal", "low", "medium", "high", "xhigh", "max"),
    "opencode/subq-savant-1.4-free": ("low", "high", "max"),
    "opencode/flint-v1.1-free": (),
    "opencode/tidepool-alpha-free": ("minimal", "low", "medium", "high", "xhigh", "max"),
    "opencode/hy4-flash-free": ("none", "high"),
    "opencode/iceman-free": (),
    "opencode/nemotron-3.5-super-vl-free": ("none", "minimal", "low", "medium", "high", "xhigh"),
    "opencode/mimo-v2.6-flash-free": (),
    "opencode/nemotron-3.5-lightning-free": (),
    "opencode/big-pickle": (),
    # Google Gemini & Gemma
    "google/gemini-3.5-flash-lite": ("minimal", "low", "medium", "high"),
    "google/gemini-flash-lite-latest": ("minimal", "low", "medium", "high"),
    "google/gemini-3.6-flash": ("minimal", "low", "medium", "high"),
    "google/gemini-3.8-flash": ("low", "medium", "high"),
    "google/gemini-flash-latest": ("low", "medium", "high"),
    "google/gemini-pro-latest": ("low", "medium", "high"),
    "google/gemini-4-hydrogen": ("low", "medium", "high", "xhigh"),
    "google/gemini-4-carbon": ("low", "medium", "high"),
    "google/gemini-4-neon": ("low", "medium", "high", "xhigh"),
    "google/gemma-4-31b-it": ("none", "thinking"),
    "google/gemma-4-26b-a4b-it": ("none", "thinking"),
    # GitHub Copilot
    "github-copilot/claude-haiku-5.5": ("low", "medium", "high", "xhigh", "max"),
    "github-copilot/claude-sonnet-5.5": ("low", "medium", "high", "xhigh", "max"),
    "github-copilot/claude-opus-5.5": ("low", "medium", "high", "xhigh", "max"),
    "github-copilot/mai-code-2-flash": ("low", "medium", "high", "xhigh", "max"),
    "github-copilot/mai-code-2": ("low", "medium", "high", "xhigh", "max"),
    "github-copilot/gpt-5.3-codex": ("low", "medium", "high", "xhigh"),
    "github-copilot/gpt-6-luna": ("none", "low", "medium", "high", "xhigh", "max"),
    "github-copilot/gpt-6.2-sol": ("low", "medium", "high", "xhigh", "max"),
    "github-copilot/auto": ("efficiency", "balance", "intelligence"),
}

OPENCODE_FREE_CATALOG = {
    "deepseek v4.1 flash free": "opencode/deepseek-v4.1-flash-free#low",
    "muse ember 1.1 free": "opencode/muse-ember-1.1-free#medium",
    "subq savant 1.4 free": "opencode/subq-savant-1.4-free#low",
    "flint v1.1 free": "opencode/flint-v1.1-free",
    "tidepool alpha free": "opencode/tidepool-alpha-free#medium",
    "hy4 flash free": "opencode/hy4-flash-free",
    "iceman free": "opencode/iceman-free",
    "nemotron 3.5 super vl free": "opencode/nemotron-3.5-super-vl-free#medium",
    "mimo-v2.6-flash free": "opencode/mimo-v2.6-flash-free",
    "nemotron 3.5 lightning free": "opencode/nemotron-3.5-lightning-free",
    "big pickle": "opencode/big-pickle",
}

GEMINI_CATALOG = {
    "gemini 3.5 flash lite": "google/gemini-3.5-flash-lite",
    "gemini flash-lite latest": "google/gemini-flash-lite-latest",
    "gemini 3.8 flash": "google/gemini-3.8-flash",
    "gemini flash": "google/gemini-3.8-flash",
    "gemini flash latest": "google/gemini-flash-latest",
    "gemini pro": "google/gemini-pro-latest",
    "gemini pro latest": "google/gemini-pro-latest",
    "gemini 4 neon": "google/gemini-4-neon",
    "gemma 4 31b it": "google/gemma-4-31b-it",
    "gemma 4 26b a4b it": "google/gemma-4-26b-a4b-it",
}

COPILOT_CATALOG = {
    "claude haiku 5.5": "github-copilot/claude-haiku-5.5",
    "claude sonnet 5.5": "github-copilot/claude-sonnet-5.5",
    "claude opus 5.5": "github-copilot/claude-opus-5.5",
    "mai code 2 flash": "github-copilot/mai-code-2-flash",
    "mai code 2": "github-copilot/mai-code-2",
    "gpt-5.3 codex": "github-copilot/gpt-5.3-codex",
    "gpt-6 luna": "github-copilot/gpt-6-luna",
    "gpt-6.2 sol": "github-copilot/gpt-6.2-sol",
}

MODEL_NAMES = {**COPILOT_CATALOG, **OPENCODE_FREE_CATALOG, **GEMINI_CATALOG}
ROLES = ("lead", "scout", "merger", "fast_reviewer", "reviewer", "sec_reviewer")

DEFAULT_PRESET = "free"

PRESETS = {
    "free": {
        "lead": "opencode/mimo-v2.6-flash-free",
        "scout": "opencode/mimo-v2.6-flash-free",
        "merger": "opencode/mimo-v2.6-flash-free",
        "fast_reviewer": "opencode/nemotron-3.5-super-vl-free#low",
        "reviewer": "opencode/nemotron-3.5-super-vl-free#medium",
        "sec_reviewer": "opencode/nemotron-3.5-super-vl-free#high",
    },
    "free-muse": {
        "lead": "opencode/flint-v1.1-free",
        "scout": "opencode/flint-v1.1-free",
        "merger": "opencode/hy4-flash-free#none",
        "fast_reviewer": "opencode/muse-ember-1.1-free#low",
        "reviewer": "opencode/muse-ember-1.1-free#high",
        "sec_reviewer": "opencode/tidepool-alpha-free#high",
    },
    "free-deepseek": {
        "lead": "opencode/flint-v1.1-free",
        "scout": "opencode/mimo-v2.6-flash-free",
        "merger": "opencode/mimo-v2.6-flash-free",
        "fast_reviewer": "opencode/hy4-flash-free#none",
        "reviewer": "opencode/deepseek-v4.1-flash-free#high",
        "sec_reviewer": "opencode/tidepool-alpha-free#high",
    },
    "free-gemma": {
        "lead": "google/gemma-4-26b-a4b-it#none",
        "scout": "google/gemma-4-26b-a4b-it#none",
        "merger": "google/gemma-4-26b-a4b-it#none",
        "fast_reviewer": "google/gemma-4-26b-a4b-it#thinking",
        "reviewer": "google/gemma-4-31b-it#thinking",
        "sec_reviewer": "opencode/tidepool-alpha-free#high",
    },
    "hybrid": {
        "lead": "google/gemini-3.5-flash-lite#low",
        "scout": "opencode/mimo-v2.6-flash-free",
        "merger": "opencode/mimo-v2.6-flash-free",
        "fast_reviewer": "opencode/muse-ember-1.1-free#low",
        "reviewer": "google/gemini-3.8-flash#medium",
        "sec_reviewer": "google/gemini-4-neon#high",
    },
    "triad": {
        "lead": "github-copilot/claude-haiku-5.5#low",
        "scout": "google/gemini-3.5-flash-lite#low",
        "merger": "opencode/mimo-v2.6-flash-free",
        "fast_reviewer": "opencode/muse-ember-1.1-free#low",
        "reviewer": "google/gemini-3.8-flash#medium",
        "sec_reviewer": "github-copilot/claude-sonnet-5.5#high",
    },
    "gemini": {
        "lead": "google/gemini-3.5-flash-lite#low",
        "scout": "google/gemini-3.5-flash-lite#low",
        "merger": "google/gemini-3.5-flash-lite#low",
        "fast_reviewer": "google/gemini-3.8-flash#low",
        "reviewer": "google/gemini-3.8-flash#medium",
        "sec_reviewer": "google/gemini-4-neon#high",
    },
    "inherit": {role: None for role in ROLES},
}

AGENT_ROLES = {
    "pr-review-lead": "lead",
    "pr-review-scout": "scout",
    "pr-standards-merger": "merger",
    "pr-standards-reviewer-func": "reviewer",
    "pr-standards-reviewer-perf": "fast_reviewer",
    "pr-standards-reviewer-ref": "fast_reviewer",
    "pr-standards-reviewer-sec": "sec_reviewer",
    "standards-reviewer": "reviewer",
}

AGENT_OVERRIDES = {}
AGENT_DIRS = (os.path.join(HERE, "agents"),)
_STRICT_PROVIDERS = ("opencode/", "google/", "github-copilot/")


def _validate_catalog_model(mid, label):
    if not mid or not mid.startswith(_STRICT_PROVIDERS):
        return mid
    base, sep, variant = mid.partition("#")
    if base not in VERIFIED_VARIANTS:
        provider = base.split("/", 1)[0]
        avail = sorted(k for k in VERIFIED_VARIANTS if k.startswith(provider + "/"))
        raise ValueError("unavailable %s model for %s: %r (active: %s)" % (
            provider, label, base, ", ".join(avail)))
    allowed = VERIFIED_VARIANTS[base]
    if sep:
        if not allowed:
            raise ValueError("model %r for %s does not support variants (remove #%s)" % (base, label, variant))
        if variant not in allowed:
            raise ValueError("unsupported variant #%s on %r for %s (valid: %s)" % (
                variant, base, label, ", ".join(allowed)))
    return mid


def resolve_model_id(raw, label="model"):
    if raw is None:
        return None
    val = raw.strip()
    if val.lower() in ("inherit", "none", "session"):
        return None
    if "/" in val:
        if not MODEL_RE.match(val):
            raise ValueError("invalid model id for %s: %r (expected provider/model[#variant])" % (label, val))
        return _validate_catalog_model(val, label)
    base, sep, variant = val.partition("#")
    mid = MODEL_NAMES.get(base.strip().casefold())
    if mid is None:
        raise ValueError("unknown model alias for %s: %r; pass explicit provider/model" % (label, val))
    if sep and variant:
        mid = mid.split("#", 1)[0] + "#" + variant.strip()
    return _validate_catalog_model(mid, label)


def discover_agent_files(dirs=AGENT_DIRS):
    found = []
    for d in dirs:
        if not os.path.isdir(d):
            continue
        for name in sorted(os.listdir(d)):
            if not name.endswith(".md"):
                continue
            path = os.path.join(d, name)
            found.append((name[:-3], path))
    return found


def read_frontmatter_model(text):
    if not text.startswith("---\n"):
        return None
    fm = text.split("\n---\n", 1)[0]
    m = re.search(r"^model:\s*(.+?)\s*$", fm, re.M)
    return m.group(1) if m else None


def update_frontmatter_model(text, model):
    if not text.startswith("---\n") or "\n---\n" not in text:
        raise ValueError("missing YAML frontmatter")
    fm, body = text.split("\n---\n", 1)
    lines = fm.splitlines()
    idx = next((i for i, ln in enumerate(lines) if ln.startswith("model:")), None)
    if model is None:
        if idx is not None:
            lines.pop(idx)
    elif idx is not None:
        lines[idx] = "model: %s" % model
    else:
        ins = next((i + 1 for i, ln in enumerate(lines) if ln.startswith("mode:")), None)
        if ins is None:
            ins = next((i + 1 for i, ln in enumerate(lines) if ln.startswith("description:")), 1)
        lines.insert(ins, "model: %s" % model)
    return "\n".join(lines) + "\n---\n" + body


def parse_kv_pairs(pairs, valid_keys, kind):
    out = {}
    for item in pairs or ():
        if "=" not in item:
            raise ValueError("expected %s=MODEL, got %r" % (kind, item))
        k, v = item.split("=", 1)
        k = k.strip()
        if valid_keys and k not in valid_keys:
            raise ValueError("unknown %s %r (valid: %s)" % (kind, k, ", ".join(sorted(valid_keys))))
        out[k] = resolve_model_id(v, "%s:%s" % (kind, k))
    return out


def build_plan(preset=DEFAULT_PRESET, all_model=None, role_overrides=None, agent_overrides=None, dirs=AGENT_DIRS):
    if preset not in PRESETS:
        raise ValueError("unknown preset %r (choose from %s)" % (preset, ", ".join(PRESETS)))
    roles = {r: resolve_model_id(m, "%s:%s" % (preset, r)) for r, m in PRESETS[preset].items()}
    if all_model is not None:
        resolved_all = resolve_model_id(all_model, "--all")
        roles = {r: resolved_all for r in ROLES}
    role_overrides = role_overrides or {}
    roles.update(role_overrides)
    per_agent = {}
    if preset == DEFAULT_PRESET and all_model is None:
        per_agent = {
            k: resolve_model_id(v, k)
            for k, v in AGENT_OVERRIDES.items()
            if AGENT_ROLES.get(k, "reviewer") not in role_overrides
        }
    per_agent.update(agent_overrides or {})

    plan = []
    for agent, path in discover_agent_files(dirs):
        role = AGENT_ROLES.get(agent, "reviewer")
        target = per_agent[agent] if agent in per_agent else roles[role]
        plan.append((agent, role, path, target))
    return plan


def cmd_status(args):
    expected = {a: t for a, _r, _p, t in build_plan(args.preset)}
    for agent, path in discover_agent_files():
        with open(path, encoding="utf-8") as fh:
            cur = read_frontmatter_model(fh.read())
        role = AGENT_ROLES.get(agent, "reviewer")
        exp = expected.get(agent)
        mark = "OK" if cur == exp else ("WANT %s" % (exp or "(inherit)"))
        rel = os.path.relpath(path, REPO_ROOT)
        print("%-28s  role=%-13s  current=%-38s  [%s]  (%s)" % (
            agent, role, cur or "(inherit)", mark, rel))


def cmd_presets(_args):
    print("DEFAULT_PRESET = %r\n" % DEFAULT_PRESET)
    for name, mapping in PRESETS.items():
        tag = " (default)" if name == DEFAULT_PRESET else ""
        print("[%s]%s" % (name, tag))
        for role in ROLES:
            print("  %-14s -> %s" % (role, mapping[role] or "(inherit session model)"))
        print("")


def cmd_apply(args):
    agents_known = {a for a, _ in discover_agent_files()} | set(AGENT_ROLES)
    role_ov = parse_kv_pairs(args.role, set(ROLES), "role")
    agent_ov = parse_kv_pairs(args.agent, agents_known, "agent")
    plan = build_plan(args.preset, args.all, role_ov, agent_ov)

    changed = 0
    for agent, role, path, target in plan:
        with open(path, encoding="utf-8") as fh:
            old = fh.read()
        cur = read_frontmatter_model(old)
        new = update_frontmatter_model(old, target)
        rel = os.path.relpath(path, REPO_ROOT)
        if new == old:
            continue
        changed += 1
        verb = "would update" if args.dry else "updated"
        print("%s %-52s (%s): %s -> %s" % (verb, rel, role, cur or "(inherit)", target or "(inherit)"))
        if not args.dry:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(new)
    print("%s: %d/%d agent file(s) %s (preset=%s)" % (
        "DRY RUN" if args.dry else "DONE", changed, len(plan),
        "would change" if args.dry else "updated", args.preset))


FREE_ROTATION_POOLS = ("free", "free-muse", "free-gemma")


def detect_active_preset(dirs=AGENT_DIRS):
    files = discover_agent_files(dirs)
    if not files:
        return DEFAULT_PRESET
    current = {}
    for agent, path in files:
        with open(path, encoding="utf-8") as fh:
            current[agent] = read_frontmatter_model(fh.read())
    for preset in FREE_ROTATION_POOLS + tuple(p for p in PRESETS if p not in FREE_ROTATION_POOLS):
        expected = {a: t for a, _r, _p, t in build_plan(preset, dirs=dirs)}
        if all(current.get(a) == expected.get(a) for a in current):
            return preset
    return None


def cmd_rotate(args):
    cur = detect_active_preset()
    if cur in FREE_ROTATION_POOLS:
        idx = (FREE_ROTATION_POOLS.index(cur) + 1) % len(FREE_ROTATION_POOLS)
    else:
        idx = 0
    nxt = FREE_ROTATION_POOLS[idx]
    print("ROTATE FREE POOL: %s -> %s (pools: %s)" % (
        cur or "custom", nxt, " -> ".join(FREE_ROTATION_POOLS)))
    apply_args = argparse.Namespace(preset=nxt, all=None, role=None, agent=None, dry=args.dry)
    cmd_apply(apply_args)


def _parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("status", help="show every agent's current model vs preset")
    p.add_argument("--preset", default=DEFAULT_PRESET, choices=list(PRESETS))
    p.set_defaults(fn=cmd_status)

    p = sub.add_parser("presets", help="list built-in free, hybrid, and paid presets")
    p.set_defaults(fn=cmd_presets)

    p = sub.add_parser("rotate", help="rotate across non-overlapping $0 free model pools when a daily cap is hit")
    p.add_argument("--dry", action="store_true", help="preview rotation without writing files")
    p.set_defaults(fn=cmd_rotate)

    p = sub.add_parser("apply", help="sync agent frontmatter models to the chosen config")
    p.add_argument("--preset", default=DEFAULT_PRESET, choices=list(PRESETS))
    p.add_argument("--all", help="override every agent with a single model (or 'inherit')")
    p.add_argument("--role", action="append", help="override a role: ROLE=MODEL (repeatable)")
    p.add_argument("--agent", action="append", help="override one agent: AGENT=MODEL (repeatable)")
    p.add_argument("--dry", action="store_true", help="preview changes without writing files")
    p.set_defaults(fn=cmd_apply)
    return ap


def main(argv=None):
    ap = _parser()
    args = ap.parse_args(argv)
    if not args.cmd:
        args = ap.parse_args(["status"])
    try:
        args.fn(args)
    except ValueError as exc:
        sys.exit("error: %s" % exc)


if __name__ == "__main__":
    main()
