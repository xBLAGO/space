"""Offline checks for the PR inventory. Does not read the user's repository."""
from contextlib import chdir
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import pr_inventory as scan


def branch(name, tip):
    return {"name": name, "commit": {"sha": tip}}


def pull(n, head, base):
    def side(b):
        return {"ref": b["name"], "sha": b["commit"]["sha"], "repo": {"full_name": scan.REPO}}
    return {"number": n, "draft": True, "state": "open", "head": side(head), "base": side(base)}


class InventoryTests(unittest.TestCase):
    def setUp(self):
        # The target of PR 2 has moved. PR 3 includes a merge with both sides.
        root, old, newer, topic, merged = (c * 40 for c in "abcde")
        self.graph = f"{root}\n{old} {root}\n{newer} {old}\n{topic} {old}\n{merged} {newer} {topic}\n"
        self.refs = [branch("main", root), branch("update", newer),
                     branch("feature", topic), branch("both", merged), branch("old", old)]
        main, update, feature, both, _ = self.refs
        self.prs = [pull(1, update, main), pull(2, feature, update), pull(3, both, feature)]

    def report(self, focus=(2, 3)):
        return scan.inventory(self.refs, self.prs, focus, lambda _: self.graph)

    def test_histories_and_moved_target(self):
        lines = self.report().splitlines()
        self.assertTrue(any("истории [#2]" in line for line in lines))
        rows = [line for line in lines if line.startswith("| [#")]
        self.assertTrue(rows[0].endswith("| — | — | да |"))
        self.assertIn("[#1]", rows[1])
        self.assertTrue(rows[1].endswith("| — | да | да |"))
        self.assertTrue(rows[2].endswith("| — | — | да |"))
        self.assertIn("| `old` | `bbbbbbbbbb` | — | — | да | да |", lines)

    def test_base_without_pr_and_markdown_delimiters(self):
        self.refs[-1]["name"] = "old|x`"
        self.prs[1] = pull(2, self.refs[2], self.refs[-1])
        report = self.report()
        self.assertIn("Все текущие базы", report)
        self.assertIn("| `old%7Cx%60` | `bbbbbbbbbb` | да |", report)

    def test_racing_ref_or_missing_repository(self):
        for key in ("base", "head"):
            for field, value in (("sha", "0" * 40), ("repo", None), ("repo", {"full_name": "other/repo"})):
                with self.subTest(key=key, field=field), patch.dict(self.prs[0][key], {field: value}):
                    with self.assertRaises(ValueError):
                        self.report()

    def test_missing_or_duplicate_focus(self):
        for focus in ([2, 2], [4]):
            with self.assertRaises(ValueError):
                self.report(focus)

    def test_bad_history(self):
        for data in ("", "bad-sha", "a" * 40 + " " + "a" * 40, self.graph + self.graph,
                     self.graph.split("\n", 1)[1]):
            with self.subTest(data=data), patch.object(self, "graph", data):
                with self.assertRaises(ValueError):
                    self.report()

    def test_invalid_ref_before_running_git(self):
        self.refs[-1]["commit"]["sha"] = "--all"
        with self.assertRaises(ValueError):
            self.report()

    def test_repeated_api_page(self):
        with self.assertRaises(ValueError):
            scan.inventory(self.refs * 2, self.prs, [], lambda _: self.graph)
        with self.assertRaises(ValueError):
            scan.inventory(self.refs, self.prs * 2, [], lambda _: self.graph)

    def test_pages_use_only_get(self):
        with patch.object(scan.subprocess, "check_output",
                          side_effect=[json.dumps(list(range(100))), "[100]"]) as run:
            self.assertEqual(scan.github("pulls"), list(range(101)))
        for page, call in enumerate(run.call_args_list, 1):
            self.assertEqual(call.args[0], ["gh", "api", "--hostname", "github.com", "--method", "GET",
                             f"repos/xBLAGO/space/pulls?per_page=100&page={page}&state=open"])

    def test_shallow_history(self):
        with patch.object(scan.subprocess, "check_output", return_value=b"true\n"):
            with self.assertRaises(ValueError):
                scan.git_history([])

    def test_local_git_and_offline_cli_agree(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            for role in ("AUTHOR", "COMMITTER"):
                env[f"GIT_{role}_NAME"] = "Fixture"
                env[f"GIT_{role}_EMAIL"] = "fixture@example.invalid"

            def git(*args):
                return subprocess.check_output(["git", *args], input="", text=True,
                                               cwd=folder, env=env).strip()

            git("init", "--quiet", "--object-format=sha1")
            tree = git("mktree")
            root = git("commit-tree", tree, "-m", "root")
            topic = git("commit-tree", tree, "-p", root, "-m", "topic")
            refs = [branch("main", root), branch("topic", topic)]
            prs = [pull(1, refs[1], refs[0])]
            (folder / "branches.json").write_text(json.dumps(refs))
            (folder / "pulls.json").write_text(json.dumps(prs))
            (folder / "parents.txt").write_text(git("rev-list", "--parents", topic))
            offline = subprocess.check_output(
                [sys.executable, scan.__file__, "--offline", str(folder), "--focus", "1"],
                text=True, cwd=folder, env=env)
            with chdir(folder), patch.dict(os.environ, env, clear=True):
                from_git = scan.inventory(refs, prs, [1])
            self.assertEqual(offline, from_git + "\n")
            self.assertIn("[#1]", offline)


if __name__ == "__main__":
    unittest.main()
