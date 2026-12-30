#!/usr/bin/env -S uv run --quiet --no-project --managed-python --script
"""Compare this laptop's Claude.app settings with the reference in claude/app-settings.json.

The app keeps these in its own files and does not sync them between laptops.
Only the settings in the reference are compared, and nothing is written. To
change the reference, edit it by hand. This repo is public, so keep out private
repo names, account ids and permission grants. `$HOME` and `$ACCOUNT` stand for
this laptop's home folder and signed-in account.
"""

import json
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser("~")
APP_DIR = os.path.join(HOME, "Library/Application Support/Claude")


def read_app(name):
    path = os.path.join(APP_DIR, name)
    if not os.path.exists(path):
        return {}
    with open(path) as f:
        return json.load(f)


def live_settings():
    # config.json also holds OAuth tokens. Only the account id is used from it.
    account = read_app("config.json").get("lastKnownAccountUuid")
    presets = read_app("ccd-session-presets.json").get("byAccount", {}).get(account, {}).get("presets", [])
    text = json.dumps(
        {
            "preferences": read_app("claude_desktop_config.json").get("preferences", {}),
            "presets": {p["name"]: {"target": p["target"], "settings": p.get("settings", {})} for p in presets},
        }
    )
    text = text.replace(f'"{HOME}/', '"$HOME/').replace(f'"{HOME}"', '"$HOME"')
    if account:
        text = text.replace(account, "$ACCOUNT")
    return json.loads(text)


def compare(reference, live, path):
    """Yield one line for each difference: + only here, - only in the reference, ~ reference -> here."""
    if isinstance(reference, dict) and isinstance(live, dict):
        for key, value in reference.items():
            sub = f"{path}.{key}"
            if key in live:
                yield from compare(value, live[key], sub)
            else:
                yield f"- {sub} = {json.dumps(value)}"
    elif isinstance(reference, list) and isinstance(live, list):
        yield from (f"+ {path}[] {json.dumps(item)}" for item in live if item not in reference)
        yield from (f"- {path}[] {json.dumps(item)}" for item in reference if item not in live)
    elif reference != live:
        yield f"~ {path}: {json.dumps(reference)} -> {json.dumps(live)}"


def main():
    with open(os.path.join(ROOT, "app-settings.json")) as f:
        reference = json.load(f)
    live = live_settings()

    lines = list(compare(reference["preferences"], live["preferences"], "preferences"))
    lines += compare(reference["presets"], live["presets"], "presets")
    lines += [f"+ presets.{name}" for name in live["presets"] if name not in reference["presets"]]

    print(f"{len(lines)} differences (+ only here, - only in the reference, ~ reference -> here)")
    print("\n".join(lines))
    print("The app has no file for the Code tab settings. Ask Claude to compare them with `code_tab` in claude/app-settings.json.")
    return 1 if lines else 0


if __name__ == "__main__":
    sys.exit(main())
