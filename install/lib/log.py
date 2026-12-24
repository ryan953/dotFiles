import os
import sys

COLOR = sys.stdout.isatty() and "NO_COLOR" not in os.environ


def style(code: int):
    return lambda text: f"\033[{code}m{text}\033[0m" if COLOR else str(text)


bold, dim, red, green, yellow = (style(code) for code in (1, 2, 31, 32, 33))


def heading(text): print(bold(f"\n###### {text}"))
def info(text): print(f"   --- {text}")
def warn(text): print(yellow(f"   --- {text}"))
def error(text): print(red(f"   --- {text}"))
