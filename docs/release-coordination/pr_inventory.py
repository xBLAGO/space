"""Read-only inventory of open xBLAGO/space PRs. No merge or release decisions."""
import argparse
from graphlib import TopologicalSorter
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import quote

REPO = "xBLAGO/space"
URL = "https://github.com/" + REPO


def github(endpoint):
    rows = []
    while True:
        page = len(rows) // 100 + 1
        query = f"repos/{REPO}/{endpoint}?per_page=100&page={page}"
        if endpoint == "pulls":
            query += "&state=open"
        batch = json.loads(subprocess.check_output(
            ["gh", "api", "--hostname", "github.com", "--method", "GET", query]))
        if not isinstance(batch, list):
            raise ValueError(f"Invalid GitHub response for {endpoint}")
        rows.extend(batch)
        if len(batch) < 100:
            return rows


def git_history(tips):
    git = ["git", "--no-replace-objects"]
    if subprocess.check_output(git + ["rev-parse", "--is-shallow-repository"]).strip() != b"false":
        raise ValueError("A full clone is required")
    return subprocess.check_output(
        git + ["rev-list", "--parents", "--stdin"], text=True,
        input="".join(sha + "\n" for sha in sorted(set(tips))))


def sha(value):
    if not isinstance(value, str) or not re.fullmatch("[0-9a-f]{40}", value):
        raise ValueError("Expected a full commit SHA")
    return value


def history(lines):
    parents = {}
    for line in lines.splitlines():
        commit, *sources = map(sha, line.split())
        if commit in parents:
            raise ValueError(f"Duplicate commit {commit}")
        parents[commit] = sources
    TopologicalSorter(parents).prepare()  # Reject cycles in offline data.

    def ancestors(tip):
        found, pending = set(), [tip]
        while pending:
            node = pending.pop()
            if node in found:
                continue
            if node not in parents:
                raise ValueError(f"Incomplete history at {node}")
            found.add(node)
            pending.extend(parents[node])
        return found

    return ancestors


def inventory(branches, pulls, focus, read_history=git_history):
    refs = {b["name"]: sha(b["commit"]["sha"]) for b in branches}
    if "main" not in refs or len(refs) != len(branches):
        raise ValueError("Missing main or duplicate branch")
    prs = {}
    for row in pulls:
        n = row["number"]
        if type(n) is not int or n <= 0 or n in prs or row["state"] != "open":
            raise ValueError("Expected unique open PRs")
        if type(row["draft"]) is not bool:
            raise ValueError("Missing draft status")
        for side in (row["head"], row["base"]):
            if (side["repo"] or {}).get("full_name") != REPO:
                raise ValueError(f"PR #{n} uses a fork or a missing repository")
            if refs.get(side["ref"]) != side["sha"]:
                raise ValueError(f"Branch and PR #{n} disagree. Refresh both inputs")
        prs[n] = row
    if len(set(focus)) != len(focus) or not set(focus) <= prs.keys():
        raise ValueError("Choose distinct open PRs with --focus")

    ancestors = history(read_history(refs.values()))
    for tip in set(refs.values()):
        ancestors(tip)  # Check completeness even for refs without an open PR.
    heads = {n: p["head"]["sha"] for n, p in prs.items()}
    bases = {n: p["base"]["sha"] for n, p in prs.items()}
    tracks = {"main": ancestors(refs["main"])}
    tracks.update({f"#{n}": ancestors(heads[n]) for n in focus})
    review = [n for n in sorted(prs) if bases[n] not in ancestors(heads[n])]
    sources = {p["head"]["ref"] for p in pulls}
    targets = {p["base"]["ref"] for p in pulls}

    def link(n):
        return f"[#{n}]({URL}/pull/{n})"

    def status(tip):
        return ["да" if tip in chain else "—" for chain in tracks.values()]

    def table(headers, rows):
        output = [headers, ["---"] * len(headers), *rows]
        return ["| " + " | ".join(row) + " |" for row in output]

    lines = [
        "# Открытые запросы xBLAGO/space", "",
        f"Веток — {len(refs)}. Открытых PR — {len(prs)}, черновиков — "
        f"{sum(p['draft'] for p in pulls)}. Основная ветка — `{refs['main']}`.", "",
        "Столбцы справа показывают, входит ли указанный коммит в историю каждой ветки, "
        "включая саму вершину. Прочерк означает отсутствие этого SHA. "
        "При переносе правки другим коммитом её содержание проверяют отдельно.", "",
        ("Текущая база отсутствует в истории " + ", ".join(map(link, review)) + "."
         if review else "Все текущие базы входят в историю своих PR."), "",
    ]
    rows = []
    for n in sorted(prs, reverse=True):
        base = prs[n]["base"]["ref"]
        owners = [link(i) for i in sorted(prs) if prs[i]["head"]["ref"] == base]
        rows.append([link(n), "Draft" if prs[n]["draft"] else "Open",
                     ", ".join(owners) or f"`{quote(base)}`",
                     f"`{bases[n][:10]}`", f"[`{heads[n][:10]}`]({URL}/commit/{heads[n]})",
                     *status(heads[n])])
    lines += table(["PR", "Статус", "База", "SHA базы", "SHA PR", *tracks], rows)
    lines += ["", "## Остальные ветки", "",
              "Отсутствие открытого PR не означает, что ветку можно удалить.", ""]
    rows = [[f"`{quote(ref)}`", f"`{refs[ref][:10]}`", "да" if ref in targets else "—",
             *status(refs[ref])] for ref in sorted(refs.keys() - sources - {"main"})]
    lines += table(["Ветка", "SHA", "База открытого PR", *tracks], rows)
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--focus", type=int, nargs="*", default=[63, 59],
                        help="Open PRs for ancestry columns, default 63 59")
    parser.add_argument("--offline", type=Path, help="Read branches.json, pulls.json and parents.txt")
    args = parser.parse_args()
    try:
        if args.offline:
            def read(name):
                return (args.offline / name).read_text(encoding="utf-8")
            report = inventory(json.loads(read("branches.json")), json.loads(read("pulls.json")),
                               args.focus, lambda _: read("parents.txt"))
        else:
            report = inventory(github("branches"), github("pulls"), args.focus)
    except (OSError, ValueError, TypeError, KeyError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
    print(report)


if __name__ == "__main__":
    main()
