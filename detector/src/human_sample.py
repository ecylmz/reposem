"""Draw and analyze the validation sample of the detector and of the declaration labels.

Usage:
  python human_sample.py score   # score uniformly drawn commits of the RQ7 repositories
  python human_sample.py draw    # draw the four strata and write the rating items
  python human_sample.py page    # write the rating page, rating.html
  python human_sample.py analyze LABELS.json   # shares per stratum with Wilson intervals
  python human_sample.py tex     # write numbers_validation.tex for the paper from analysis.json

Strata (all drawn with seeds derived from the master seed):
  A  RQ7 repositories (no ignore file), commits that the frozen detector flags
  B  RQ7 repositories, commits that it does not flag
  C  final repositories, declared commits (positive labels)
  D  final repositories, undeclared commits that the detector flags
The reviewer sees the items in a random order, without stratum or score. A share of the
items is shown a second time, as a consistency check.
"""

from __future__ import annotations

import csv
import json
import pickle
import random
import subprocess
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from common import CONFIG, DETECTOR, FEATURES, clone_dir, commit_features, git, seed_for

OUT = DETECTOR / "results" / "human-validation"
MODEL_DIR = DETECTOR / "results" / "develop-matched-2"
PER_REPO = 200
SIZES = {"A": 100, "B": 40, "C": 50, "D": 50}
REPEAT_SHARE = 0.10
DIFF_LINES = 400


def load_model():
    with open(MODEL_DIR / "models.pkl", "rb") as f:
        model = pickle.load(f)["full"]
    thr = json.loads((MODEL_DIR / "summary.json").read_text())["threshold"]
    return model, thr


def score_repo(name: str) -> list[dict]:
    rec = json.loads((DETECTOR / "results" / "rq7-final" / f"{name.replace('/', '__')}.json").read_text())
    if rec.get("status") != "OK":
        return []
    repo = clone_dir(name)
    shas = git(repo, "log", "--no-merges", "--min-parents=1", "--format=%H", rec["head"]).decode().split()
    rng = random.Random(seed_for("human", name))
    pick = rng.sample(shas, min(PER_REPO, len(shas)))
    rows = []
    for sha in pick:
        try:
            fx = commit_features(repo, sha)
        except Exception:  # noqa: BLE001 - an unreadable commit is skipped
            continue
        rows.append({"repo": name, "sha": sha, **{c: fx[c] for c in FEATURES}})
    return rows


def score() -> None:
    model, _ = load_model()
    names = (DETECTOR / "results" / "rq7-frame" / "rq7_repos.txt").read_text().split()
    with Pool(CONFIG["workers"]) as pool:
        rows = [r for part in pool.imap_unordered(score_repo, names) for r in part]
    x = np.array([[r[c] for c in model["columns"]] for r in rows], float)
    for r, s in zip(rows, model["model"].predict_proba(x)[:, 1]):
        r["score"] = float(s)
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "rq7_scores.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["repo", "sha", "score"], extrasaction="ignore")
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: (r["repo"], r["sha"])))
    print(f"{len(rows)} commits from {len({r['repo'] for r in rows})} repositories", file=sys.stderr)


def spread(rows: list[dict], n: int, rng: random.Random) -> list[dict]:
    """Draw n rows, at most one per repository per round, so that few repositories cannot dominate."""
    by_repo: dict[str, list[dict]] = {}
    for r in rows:
        by_repo.setdefault(r["repo"], []).append(r)
    for v in by_repo.values():
        rng.shuffle(v)
    out: list[dict] = []
    while len(out) < n and any(by_repo.values()):
        repos = [k for k, v in by_repo.items() if v]
        rng.shuffle(repos)
        for k in repos[: n - len(out)]:
            out.append(by_repo[k].pop())
    return out


def show(repo: Path, sha: str, *extra: str) -> str:
    out = subprocess.run([CONFIG["git"], "-C", str(repo), "show", "--no-color", "--format=", "--stat=120,80",
                          "--patch", "-U2", *extra, sha], capture_output=True, text=True, errors="replace").stdout
    lines = [ln if len(ln) <= 240 else ln[:240] + " [...]" for ln in out.splitlines()]
    if len(lines) > DIFF_LINES:
        lines = lines[:DIFF_LINES] + [f"... ({len(lines) - DIFF_LINES} more lines; open the commit on GitHub)"]
    return "\n".join(lines)


def item(name: str, sha: str) -> dict:
    repo = clone_dir(name)
    meta = git(repo, "show", "-s", "--format=%as%x00%an%x00%B", sha).decode("utf-8", "replace")
    date, author, message = (meta.split("\x00", 2) + ["", ""])[:3]
    return {"repo": name, "sha": sha, "date": date, "author": author, "message": message.strip()[:3000],
            "url": f"https://github.com/{name}/commit/{sha}", "diff": show(repo, sha), "diff_w": show(repo, sha, "-w")}


def draw() -> None:
    model, thr = load_model()
    rng = random.Random(seed_for("human-draw"))
    rq7 = list(csv.DictReader(open(OUT / "rq7_scores.csv")))
    for r in rq7:
        r["score"] = float(r["score"])
    final = set((DETECTOR / "results" / "final_repos.txt").read_text().split())
    feats = [r for r in csv.DictReader(open(DETECTOR / "results" / "features-2" / "features.csv"))
             if r["repo"] in final and r["status"] == "ok"]
    x = np.array([[float(r[c]) for c in model["columns"]] for r in feats], float)
    for r, s in zip(feats, model["model"].predict_proba(x)[:, 1]):
        r["score"] = float(s)
    pools = {
        "A": [r for r in rq7 if r["score"] >= thr],
        "B": [r for r in rq7 if r["score"] < thr],
        "C": [r for r in feats if r["label"] == "1"],
        "D": [r for r in feats if r["label"] == "0" and r["score"] >= thr],
    }
    key, chosen = [], []
    for s, n in SIZES.items():
        for r in spread(pools[s], n, rng):
            key.append({"stratum": s, "repo": r["repo"], "sha": r["sha"], "score": round(r["score"], 4),
                        "pool_size": len(pools[s])})
            chosen.append((r["repo"], r["sha"]))
    with Pool(CONFIG["workers"]) as pool:
        items = pool.starmap(item, chosen)
    order = list(range(len(items)))
    rng.shuffle(order)
    repeats = rng.sample(order[: len(order) // 2], round(REPEAT_SHARE * len(order)))
    seq = [{"id": f"i{k:03d}", **items[i]} for k, i in enumerate(order)]
    ids = {i: f"i{k:03d}" for k, i in enumerate(order)}
    for j, i in enumerate(repeats):
        seq.append({"id": f"r{j:03d}", "repeat_of": ids[i], **items[i]})
    for k, entry in zip(range(len(key)), key):
        entry["id"] = ids[k]
    (OUT / "items.json").write_text(json.dumps(seq, ensure_ascii=False))
    (OUT / "key.json").write_text(json.dumps({"threshold": thr, "sizes": SIZES, "items": key}, indent=1))
    print({s: len(p) for s, p in pools.items()}, f"{len(seq)} items", file=sys.stderr)


def page() -> None:
    """Embed the items in the rating page; the page shows neither stratum, score, nor repeat status."""
    items = [{k: v for k, v in it.items() if k != "repeat_of"} for it in json.loads((OUT / "items.json").read_text())]
    data = json.dumps(items, ensure_ascii=False).replace("</", "<\\/")
    template = (Path(__file__).parent / "human_rating.template.html").read_text()
    (OUT / "rating.html").write_text(template.replace("__ITEMS__", data))


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / (1 + z * z / n)
    return (c - h, c + h)


def kappa(pairs: list[tuple[str, str]]) -> float:
    cats = sorted({c for p in pairs for c in p})
    n = len(pairs)
    po = sum(a == b for a, b in pairs) / n
    pe = sum((sum(a == c for a, _ in pairs) / n) * (sum(b == c for _, b in pairs) / n) for c in cats)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def analyze(path: str) -> None:
    labels = {a["id"]: a for a in json.loads(Path(path).read_text())["answers"] if a.get("label")}
    key = json.loads((OUT / "key.json").read_text())
    items = json.loads((OUT / "items.json").read_text())
    res: dict = {"threshold": key["threshold"], "strata": {}}
    for s in SIZES:
        ids = [e["id"] for e in key["items"] if e["stratum"] == s]
        got = [labels[i]["label"] for i in ids if i in labels]
        sure = [g for g in got if g != "unsure"]
        k_strict = sum(g == "mechanical" for g in sure)
        k_loose = sum(g in ("mechanical", "mixed") for g in sure)
        cats = {}
        for i in ids:
            if i in labels and labels[i].get("category"):
                cats[labels[i]["category"]] = cats.get(labels[i]["category"], 0) + 1
        res["strata"][s] = {"drawn": len(ids), "labelled": len(got), "unsure": len(got) - len(sure),
                            "mechanical": k_strict, "mechanical_or_mixed": k_loose,
                            "share_strict": k_strict / len(sure) if sure else None,
                            "ci_strict": wilson(k_strict, len(sure)),
                            "share_loose": k_loose / len(sure) if sure else None,
                            "ci_loose": wilson(k_loose, len(sure)), "categories": cats,
                            "pool_size": next((e["pool_size"] for e in key["items"] if e["stratum"] == s), None)}
    pairs = [(labels[it["repeat_of"]]["label"], labels[it["id"]]["label"]) for it in items
             if it.get("repeat_of") and it["id"] in labels and it["repeat_of"] in labels]
    res["intra_rater"] = {"pairs": len(pairs), "agreement": sum(a == b for a, b in pairs) / len(pairs) if pairs else None,
                          "kappa": kappa(pairs) if pairs else None}
    (OUT / "analysis.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


def tex() -> None:
    res = json.loads((OUT / "analysis.json").read_text())
    pct = lambda x: f"{100 * x:.0f}"
    lines = ["% Generated by human_sample.py tex from results/human-validation/analysis.json. Do not edit."]
    names = {"A": "Flagged", "B": "Unflagged", "C": "Declared", "D": "Undeclared"}
    total = 0
    for s, r in res["strata"].items():
        n = names[s]
        total += r["drawn"]
        vals = {"N": str(r["drawn"]), "Pool": f"{r['pool_size']:,}".replace(",", "{,}"),
                "Mech": str(r["mechanical"]), "MechMixed": str(r["mechanical_or_mixed"]),
                "Pct": pct(r["share_strict"]), "Lo": pct(r["ci_strict"][0]), "Hi": pct(r["ci_strict"][1]),
                "LoosePct": pct(r["share_loose"]), "LooseLo": pct(r["ci_loose"][0]), "LooseHi": pct(r["ci_loose"][1])}
        lines += [f"\\newcommand{{\\Val{n}{k}}}{{{v}}}" for k, v in vals.items()]
    lines.append(f"\\newcommand{{\\ValItems}}{{{total}}}")
    lines.append(f"\\newcommand{{\\ValRepeats}}{{{res['intra_rater']['pairs']}}}")
    (OUT / "numbers_validation.tex").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "analyze":
        analyze(sys.argv[2])
    else:
        {"score": score, "draw": draw, "page": page, "tex": tex}[cmd]()
