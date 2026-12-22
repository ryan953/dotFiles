#!/usr/bin/env -S uv run --quiet --no-project --managed-python --script
"""Copy Claude.app (desktop) preferences between laptops through claude/app/<profile>.json.

The app keeps these in its own files, not in ~/.claude/settings.json, and does
not sync them through the account. Only an allow-list is copied. config.json
holds OAuth tokens: only the account id is used from it.

Usage:
  app-settings.py export [--profile NAME]   app files -> claude/app/<profile>.json
  app-settings.py import [--profile NAME]   claude/app/<profile>.json -> app files (quit the app first)

Two sections are kept as they are by export, because the app stores their
values in no readable file:
- `code_tab`: ask Claude to apply each value with its Code tab settings tool.
- `manual`: set these by hand in Settings; Claude may not change them.

Not copied, on purpose: permission grants (bypass gate, computer use, the
browser pane's site and private-network grants), device names, sidebar
sections, and anything else that grants access without a prompt. The project
order is left out because it names private repos, and this repo is public.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import uuid

ROOT = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.environ.get(
    "CLAUDE_APP_DIR", os.path.expanduser("~/Library/Application Support/Claude")
)
DESKTOP = os.path.join(APP_DIR, "claude_desktop_config.json")
PRESETS = os.path.join(APP_DIR, "ccd-session-presets.json")
CONFIG = os.path.join(APP_DIR, "config.json")

PREFERENCES = [
    # Remote Control
    "ccRemoteControlDefaultEnabled",
    "remoteControlExcludedFolders",
    "remoteControlPinnedFolders",
    # Browser
    "coworkBrowserToolsEnabled",
    "coworkPreferredBrowser",
    "coworkWebSearchEnabled",
    "launchPreviewStorage",
    # Other
    "ccdScheduledTasksEnabled",
    "coworkScheduledTasksEnabled",
    "sidebarMode",
]
# Stored per account as {account uuid: value}; the export keeps this account's value.
PREFERENCES_PER_ACCOUNT = ["coworkModelAutoFallbackByAccount"]
CODE_PREFS = [
    "cc-landing-worktree-enabled",
    "claude-code-preferred-editor",
    "epitaxy-diff-hide-whitespace",
    "epitaxy-pr-create-mode",
    "epitaxy-transcript-links-in-preview",
]

HOME = os.path.expanduser("~")


def portable(value, to_file):
    """Swap the home folder for "$HOME" in the file, so the paths fit any user name."""
    if isinstance(value, dict):
        return {k: portable(v, to_file) for k, v in value.items()}
    if isinstance(value, list):
        return [portable(v, to_file) for v in value]
    if isinstance(value, str):
        old, new = (HOME, "$HOME") if to_file else ("$HOME", HOME)
        if value == old or value.startswith(old + "/"):
            return new + value[len(old) :]
    return value


def profile_name(given):
    if given:
        return given
    return subprocess.check_output(
        [os.path.join(ROOT, "..", "templates", "bin", "dotfiles-profile")], text=True
    ).strip()


def read_json(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path) as f:
        return json.load(f)


def write_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        if os.path.exists(path):
            shutil.copymode(path, tmp)
        f.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    os.replace(tmp, path)


def account_id():
    """The signed-in account, which some preferences and the presets are stored under."""
    return read_json(CONFIG, {}).get("lastKnownAccountUuid")


def export(path):
    prefs = read_json(DESKTOP, {}).get("preferences", {})
    presets = read_json(PRESETS, {})
    code = prefs.get("epitaxyPrefs", {})
    account = account_id()

    out = read_json(path, {})
    out["preferences"] = {k: prefs[k] for k in PREFERENCES if k in prefs}
    for key in PREFERENCES_PER_ACCOUNT:
        if account in prefs.get(key, {}):
            out["preferences"][key] = prefs[key][account]
    out["code"] = {k: code[k] for k in CODE_PREFS if k in code}
    # The app sorts these by last use. By name, a new export shows only real changes.
    out["presets"] = [
        {"name": p["name"], "target": p["target"], "settings": p.get("settings", {})}
        for p in sorted(
            presets.get("byAccount", {}).get(account, {}).get("presets", []),
            key=lambda p: p["name"],
        )
    ]
    out.setdefault("code_tab", {})
    out.setdefault("manual", {})
    write_json(path, portable(out, to_file=True))
    print(f"Wrote {path}")


def app_running():
    return subprocess.run(["pgrep", "-x", "Claude"], capture_output=True).returncode == 0


def import_(path):
    if app_running() and "CLAUDE_APP_DIR" not in os.environ:
        sys.exit("Quit Claude.app first: it rewrites its files on exit.")
    data = read_json(path)
    if data is None:
        sys.exit(f"No file: {path}")
    data = portable(data, to_file=False)

    desktop = read_json(DESKTOP, {})
    presets = read_json(PRESETS, {"byAccount": {}})
    prefs = desktop.setdefault("preferences", {})
    account = account_id()

    stamp = time.strftime("%Y%m%d-%H%M%S")
    for f in (DESKTOP, PRESETS):
        if os.path.exists(f):
            shutil.copy2(f, f"{f}.bak-{stamp}")

    for key, value in data.get("preferences", {}).items():
        if key in PREFERENCES_PER_ACCOUNT:
            if account:
                prefs.setdefault(key, {})[account] = value
        else:
            prefs[key] = value
    prefs.setdefault("epitaxyPrefs", {}).update(data.get("code", {}))
    write_json(DESKTOP, desktop)

    if not account:
        print("   --- Skipped the presets: sign in to Claude.app, then import again")
    else:
        mine = presets.setdefault("byAccount", {}).setdefault(account, {"presets": []})
        names = {p["name"] for p in mine["presets"]}
        now = int(time.time() * 1000)
        for p in data.get("presets", []):
            if p["name"] not in names:
                mine["presets"].append(
                    {"id": str(uuid.uuid4()), "createdAt": now, "lastUsedAt": now, **p}
                )
        write_json(PRESETS, presets)

    print(f"Imported {path} (backups: *.bak-{stamp})")
    if data.get("code_tab"):
        print("Ask Claude to apply the code_tab values with its Code tab settings tool.")
    for key, value in data.get("manual", {}).items():
        print(f"   --- Set by hand in Settings: {key} = {value}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["export", "import"])
    parser.add_argument("--profile")
    args = parser.parse_args()
    path = os.path.join(ROOT, "app", f"{profile_name(args.profile)}.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    export(path) if args.action == "export" else import_(path)


if __name__ == "__main__":
    main()
