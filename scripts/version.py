"""Calculate a hardware release version from a PR marker and existing tags."""
import re

VERSION = re.compile(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")


def release_request(body):
    tokens = re.findall(r"<semver:[^>\r\n]*>?", body, re.I)
    if not tokens:
        return None
    allowed = {"<semver:major>": "major", "<semver:minor>": "minor",
               "<semver:patch>": "patch"}
    if (len(tokens) != 1 or tokens[0] not in allowed
            or tokens[0] not in [line.strip() for line in body.splitlines()]):
        raise ValueError("Expected one standalone <semver:major>, <semver:minor> or <semver:patch>")
    return allowed[tokens[0]]


def next_version(kind, tags, initial="v0.1.0"):
    if kind not in {"major", "minor", "patch"}:
        raise ValueError("Invalid version increment")
    if not VERSION.fullmatch(initial):
        raise ValueError("Invalid initial release version")
    versions = [tuple(map(int, match.groups())) for tag in tags
                if (match := VERSION.fullmatch(tag))]
    if not versions:
        return initial
    a, b, c = max(versions)
    a, b, c = {"major": (a+1, 0, 0), "minor": (a, b+1, 0),
               "patch": (a, b, c+1)}[kind]
    return f"v{a}.{b}.{c}"
