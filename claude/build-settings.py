#!/usr/bin/env -S uv run --quiet --no-project --managed-python --script
"""Build ~/.claude/settings.json for this host from the layers in claude/settings/.

Claude Code reads one user settings file and has no include, so each host gets
a generated copy. The app writes to that copy too (model, plugins, theme), and
`--drift` lists those writes so they can go back into a layer.

Usage: build-settings.py [--profile NAME] [--drift [FILE]]
"""

import argparse
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
LAYERS = {
    "work": ["base", "macos", "work"],
    "personal": ["base", "macos", "personal"],
    "srv": ["base", "srv"],
    "srv-claude": ["base", "srv-claude"],
}


def merge(a, b):
    """Deep-merge b into a. Lists are a union in order, so "$defaults" stays first."""
    if isinstance(a, dict) and isinstance(b, dict):
        out = dict(a)
        for key, value in b.items():
            out[key] = merge(a[key], value) if key in a else value
        return out
    if isinstance(a, list) and isinstance(b, list):
        return a + [item for item in b if item not in a]
    return b


def build(profile):
    settings = {}
    for layer in LAYERS[profile]:
        with open(os.path.join(ROOT, "settings", f"{layer}.json")) as f:
            settings = merge(settings, json.load(f))
    # Claude rewrites these paths in full when it adds the marketplace. Writing them
    # the same way keeps that from looking like an edit.
    for market in settings.get("extraKnownMarketplaces", {}).values():
        if "path" in market["source"]:
            market["source"]["path"] = os.path.expanduser(market["source"]["path"])
    return settings


def drift(built, live, path=""):
    """Yield one line for each difference: + only in live, - only in built, ~ changed."""
    if isinstance(built, dict) and isinstance(live, dict):
        for key in sorted(set(built) | set(live)):
            sub = f"{path}.{key}" if path else key
            if key not in live:
                yield f"- {sub}"
            elif key not in built:
                yield f"+ {sub} = {json.dumps(live[key], ensure_ascii=False)}"
            else:
                yield from drift(built[key], live[key], sub)
    elif isinstance(built, list) and isinstance(live, list):
        for item in live:
            if item not in built:
                yield f"+ {path}[] {json.dumps(item, ensure_ascii=False)[:160]}"
        for item in built:
            if item not in live:
                yield f"- {path}[] {json.dumps(item, ensure_ascii=False)[:160]}"
    elif built != live:
        yield f"~ {path}: {json.dumps(built)} -> {json.dumps(live)}"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile")
    parser.add_argument("--drift", nargs="?", const=os.path.expanduser("~/.claude/settings.json"))
    args = parser.parse_args()

    profile = args.profile or subprocess.check_output(
        [os.path.join(ROOT, "..", "templates", "bin", "dotfiles-profile")], text=True
    ).strip()
    built = build(profile)

    if args.drift:
        with open(args.drift) as f:
            lines = list(drift(built, json.load(f)))
        print(f"profile: {profile}  ({len(lines)} differences; + = only in {args.drift})")
        print("\n".join(lines))
        return 1 if lines else 0

    sys.stdout.write(json.dumps(built, indent=2, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
