"""Reproduce the two offline trials in new local directories. No fetch or push."""
import argparse
from pathlib import Path
import os
import subprocess

HERE = Path(__file__).resolve().parent
TREES = {
    # Git tree IDs of PRs 26, 59, 66 (after 67), 40 and 64 respectively.
    26: "f175187fa7e719d150032efecdec2b69af33aa06",
    59: "680acd5468d275045a693770c57c721af4eace02",
    66: "ca1cf105111923df548959052511ff7ff5279418",
    40: "4d78da2a0875a2d3a8bcf4632965604dd2c04ce5",
    64: "dd42aeef001592b6ee854c2851a616d5e8fe62a7",
}
EXPECTED = {
    "agent-help": "052443843e2088be5626ad2c7d348bf87f055e38",
    "guard-readme": "272e041efbf5a533761cbb86fecd031424bf016e",
}


def git(root, *args, data=b""):
    return subprocess.check_output(
        ["git", "--no-replace-objects", "-c", "core.hooksPath=" + os.devnull, *args],
        cwd=root, input=data,
    )


def entries(repo, number):
    rows = git(repo, "ls-tree", "-r", "-z", TREES[number])
    items = {}
    for row in rows.split(b"\0"):
        if row:
            spec, path = row.split(b"\t", 1)
            items[path] = spec
    return items


def combine(repo, trial):
    if trial == "guard-readme":
        result = entries(repo, 40)
        result[b"README.md"] = entries(repo, 64)[b"README.md"]
        return result

    base, help_branch, personal = (entries(repo, n) for n in (26, 59, 66))
    result = {}
    for path in personal.keys() | help_branch.keys():
        if path.startswith(b"docs/") and not (
            path.startswith((b"docs/uel01/", b"docs/governance092/"))
            or path in (b"docs/uel03/checkpoint-vectors.json", b"docs/personal02/situations.json")
        ):
            continue
        # The patch resolves every overlapping edit relative to the personal branch.
        use_help = path not in personal or personal[path] == base.get(path)
        result[path] = help_branch[path] if use_help else personal[path]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", choices=EXPECTED)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if any(os.getenv(name) for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE",
                                       "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY")):
        parser.error("Use a regular checkout without Git path overrides")
    source = Path(os.fsdecode(git(".", "rev-parse", "--show-toplevel").strip())).resolve()
    out = args.output.resolve()
    if out.exists() or out.is_relative_to(source):
        parser.error("Choose a new directory outside the source checkout")
    items = combine(source, args.trial)
    patch = (HERE / (args.trial + ".patch")).read_bytes()
    out.mkdir()
    git(source, "clone", "--no-checkout", "--no-hardlinks", "--local", "--quiet",
        str(source), str(out))
    git(out, "remote", "remove", "origin")
    git(out, "read-tree", "--empty")
    records = b"".join(items[p] + b"\t" + p + b"\0" for p in sorted(items))
    git(out, "update-index", "-z", "--index-info", data=records)
    git(out, "apply", "--cached", "--whitespace=error", "-", data=patch)
    tree = git(out, "write-tree").decode().strip()
    if tree != EXPECTED[args.trial]:
        raise SystemExit("Unexpected tree: " + tree)
    commit = git(out, "-c", "user.name=Local trial", "-c", "user.email=trial@example.invalid",
                 "-c", "commit.gpgSign=false", "commit-tree", tree, "-m",
                 "Synthetic trial only. Do not publish as a release.").decode().strip()
    git(out, "checkout", "--detach", "--quiet", commit)
    git(out, "checkout-index", "--all")
    if git(out, "status", "--porcelain"):
        raise SystemExit("Working copy differs from the verified tree")
    print(args.trial, tree, out)


if __name__ == "__main__":
    main()

