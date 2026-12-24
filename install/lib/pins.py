# Ways to write down a pinned version. See the note in ../config.py before
# changing how these are called.
from dataclasses import dataclass


@dataclass(frozen=True)
class Repo:
    repo: str
    ref: str | None = None  # None follows the default branch

    @property
    def name(self) -> str:
        return self.repo.split("/")[1]

    @property
    def url(self) -> str:
        return f"https://github.com/{self.repo}.git"

    @property
    def version(self) -> str:
        return self.ref.removeprefix("v")

    def release_url(self, file: str) -> str:
        return f"https://github.com/{self.repo}/releases/download/{self.ref}/{file.replace('{tag}', self.ref)}"


def github(repo: str, tag: str) -> Repo:
    """A GitHub release."""
    return Repo(repo, tag)


def git(repo: str, branch: str, commit: str) -> Repo:
    """A commit, for repos without releases. Only Renovate uses `branch`."""
    return Repo(repo, commit)


def npm(name: str, version: str) -> str:
    """An npm package, as the spec npm and npx take."""
    return f"{name}@{version}"


@dataclass(frozen=True)
class Binary:
    """An executable in a release's .tar.gz. {tag} in the archive name comes from the pin."""

    bin: str
    pin: Repo
    archive: str
