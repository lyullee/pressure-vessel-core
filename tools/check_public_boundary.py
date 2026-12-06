"""Verify the local candidate's file inventory and basic publication boundaries."""

import argparse
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re
import stat
import sys


MANIFEST = "PUBLIC_MANIFEST.json"
TOP_LEVEL = {".gitattributes", ".gitignore", "CITATION.cff", "LICENSE", "NOTICE.md", "README.md", "pyproject.toml"}
PUBLISH_WORKFLOW = ".github/workflows/publish.yml"
SOURCE_DIRECTORIES = {"pressure_vessel_core", "tests", "tools"}
TEXT_TOKEN = re.compile(
    r"(?im)%(?:PDF)-|BEGIN [A-Z ]*PRIVATE KEY|\b(?:gh[pousr]_|github_pat_)[A-Za-z0-9_]{20,}"
    r"|\b[A-Z]:[\\/]+Users[\\/]|^\s*(?:from|import)\s+bpvc\b"
    r"|^\s*from\s+\.(_resources|_lookup)\b"
)


def regular_files(folder, skip_git=False):
    for entry in folder.iterdir():
        info = entry.stat(follow_symlinks=False)
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError(f"Linked path: {entry.name}")
        if skip_git and entry.name == ".git":
            continue
        if stat.S_ISDIR(info.st_mode):
            yield from regular_files(entry)
        elif stat.S_ISREG(info.st_mode):
            yield entry
        else:
            raise ValueError(f"Special file: {entry.name}")


def allowed_file(name):
    path = PurePosixPath(name)
    return name in TOP_LEVEL or name == PUBLISH_WORKFLOW or (
        len(path.parts) == 2
        and path.parts[0] in SOURCE_DIRECTORIES
        and re.fullmatch(r"[a-z][a-z0-9_]*\.py|_[a-z0-9_]+\.py", path.name)
    )


def verify(root, checkout=False):
    actual = {path.relative_to(root).as_posix(): path for path in regular_files(root, skip_git=checkout)}
    metadata = json.loads(actual.pop(MANIFEST).read_text(encoding="utf-8"))
    if metadata["project"] != "PressureVesselCore" or metadata["status"] != "release":
        raise ValueError("Unexpected release manifest metadata")
    expected = metadata["files"]
    missing = expected.keys() - actual.keys()
    extra = actual.keys() - expected.keys()
    if missing or extra:
        raise ValueError(f"Manifest mismatch. Missing: {sorted(missing)}. Extra: {sorted(extra)}")
    for name, digest in sorted(expected.items()):
        if not allowed_file(name):
            raise ValueError(f"Unexpected path type: {name}")
        data = actual[name].read_bytes()
        if sha256(data).hexdigest() != digest:
            raise ValueError(f"Hash mismatch: {name}")
        content = data.decode("utf-8")
        if "\x00" in content or TEXT_TOKEN.search(content):
            raise ValueError(f"Restricted content: {name}")
    return len(expected)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=Path(__file__).resolve().parents[1])
    parser.add_argument("--checkout", action="store_true", help="skip the checkout's top-level Git metadata")
    args = parser.parse_args()
    try:
        checked = verify(args.folder, checkout=args.checkout)
    except (KeyError, OSError, ValueError) as error:
        sys.exit(f"Public boundary check failed. {error}")
    print(f"Verified {checked}/{checked} candidate file hashes and paths.")
