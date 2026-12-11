#!/usr/bin/env python3
"""How often the merge rules are right, checked by hand.

Owner only: reads the private data/ folder. Does not use Relate.

    python3 eval/merge_eval.py --sample   draw the sample once; writes the two files below
    python3 eval/merge_eval.py            score the answers; writes eval/merge.md

eval/merge-check.tsv  the pairs to check, in shuffled order, without saying which
                      were merged. Answer 'same', 'different' or 'unsure' in the
                      first column. Citation metadata only.
eval/merge-key.tsv    which set each pair came from and the rule that decided it.
                      Read it only after answering.

Two sets of record pairs:
  merged  every pair the rules joined on their own (pairs joined by hand review
          are left out: they were checked already). Gives precision.
  near    pairs the rules left apart that look alike: titles at least 0.6 similar,
          or a surname in common and main titles at least 0.6 similar, leaving out
          generic titles ("Introduction") whose names differ. A seeded
          sample from two strata. Gives the count of missed merges found.
          close  a surname in common, or titles at least 0.85 similar
          loose  the rest
The sample is drawn once. Scoring reads the key, not today's rules, so a later
rebuild does not change what was checked.
"""
import argparse
import collections
import csv
import os
import random
import sys

sys.dont_write_bytecode = True
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "build"))
import build            # noqa: E402
import merge as merging  # noqa: E402
import records as recs  # noqa: E402

CHECK = os.path.join(ROOT, "eval", "merge-check.tsv")
KEY = os.path.join(ROOT, "eval", "merge-key.tsv")
REPORT = os.path.join(ROOT, "eval", "merge.md")
SEED = 20261209
PER_STRATUM = 25
SIDE = ["id", "authors", "title", "year", "publisher", "container"]
CHECK_HEAD = ["decision"] + [f"{f}_{s}" for s in "ab" for f in SIDE]
KEY_HEAD = ["id_a", "id_b", "set", "stratum", "population", "rule"]
ANSWERS = {"same", "different", "unsure"}


def side(r):
    return [r["id"], build.people_text(r), r["title"], r["year"] or "", r["publisher"] or "",
            r["container"] or ""]


def everything():
    records, _, _ = recs.load(os.path.join(ROOT, "data"))
    return records + [dict(r, publisher=r.get("publisher"), container=r.get("container"))
                      for r in build.source_records()]


def populations(records):
    clusters, _, merges = merging.merge(records, build.read_decisions())
    merged = [(a["id"], b["id"], "merged", "", why) for a, b, why in merges if why != "reviewed"]
    root = {r["id"]: k for k, c in enumerate(clusters) for r in c}
    decided = set(build.read_decisions())
    prepared = [merging.prepare(r) for r in records]
    near = []
    for i, a in enumerate(prepared):
        for b in prepared[i + 1:]:
            if root[a["id"]] == root[b["id"]] or (a["id"], b["id"]) in decided:
                continue
            if len(a["full"]) < 8 or len(b["full"]) < 8:
                continue
            if (a["full"] in merging.GENERIC or b["full"] in merging.GENERIC) and a["names"] and b["names"] \
                    and not a["names"] & b["names"]:
                continue        # "Introduction" by two different people
            r = merging.ratio(a["full"], b["full"])
            shared = bool(a["names"] & b["names"])
            if r >= .6 or (shared and merging.ratio(a["main"], b["main"]) >= .6):
                stratum = "close" if shared or r >= .85 else "loose"
                near.append((a["id"], b["id"], "near", stratum, f"titles {r:.2f} similar"
                             + (", surname in common" if shared else "")))
    return merged, near


def sample():
    for path in (CHECK, KEY):
        if os.path.exists(path):
            sys.exit(f"{os.path.relpath(path, ROOT)} exists; the sample is drawn once. Delete both files to redraw.")
    records = everything()
    by_id = {r["id"]: r for r in records}
    merged, near = populations(records)
    rng = random.Random(SEED)
    size = collections.Counter(p[3] or "merged" for p in merged + near)
    picked = list(merged)
    for stratum in ("close", "loose"):
        pool = [p for p in near if p[3] == stratum]
        picked += rng.sample(pool, min(PER_STRATUM, len(pool)))
    order = picked[:]
    rng.shuffle(order)
    with open(CHECK, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, delimiter="\t", lineterminator="\n")
        w.writerow(CHECK_HEAD)
        for a, b, *_ in order:
            w.writerow([""] + side(by_id[a]) + side(by_id[b]))
    with open(KEY, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, delimiter="\t", lineterminator="\n")
        w.writerow(KEY_HEAD)
        w.writerows([a, b, s, st, size[st or "merged"], why] for a, b, s, st, why in sorted(picked))
    print(f"merged: {size['merged']} pairs, all in the sample")
    for stratum in ("close", "loose"):
        print(f"near, {stratum}: {size[stratum]} pairs, {min(PER_STRATUM, size[stratum])} in the sample")
    print(f"wrote {os.path.relpath(CHECK, ROOT)} ({len(order)} rows) and {os.path.relpath(KEY, ROOT)}")


def score():
    with open(KEY, encoding="utf-8", newline="") as fh:
        key = {(r["id_a"], r["id_b"]): r for r in csv.DictReader(fh, delimiter="\t")}
    with open(CHECK, encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh, delimiter="\t"))
    answers, titles = {}, {}
    for r in rows:
        pair = tuple(sorted((r["id_a"], r["id_b"])))
        d = r["decision"].strip().lower()
        if d and d not in ANSWERS:
            sys.exit(f"unknown answer {d!r} for {pair}; use same, different or unsure")
        answers[pair] = d
        titles[pair] = (r["title_a"], r["title_b"])
    if set(answers) != {tuple(sorted(p)) for p in key}:
        sys.exit("merge-check.tsv and merge-key.tsv list different pairs")
    blank = sum(1 for d in answers.values() if not d)
    if blank:
        sys.exit(f"{blank} of {len(answers)} pairs not answered yet; eval/merge.md is written only when all are")

    def tally(rows_):
        return collections.Counter(answers[tuple(sorted((k["id_a"], k["id_b"])))] or "blank" for k in rows_)

    merged = [k for k in key.values() if k["set"] == "merged"]
    m = tally(merged)
    judged = m["same"] + m["different"]
    out = ["# Merge rules checked by hand", "",
           "Written by `eval/merge_eval.py`, which reads private data, so it cannot be rerun from a clone. "
           "The pairs and answers are in `eval/merge-check.tsv`; `eval/merge-key.tsv` says which set each "
           "came from. The checker answered without seeing the key.", "",
           "## Pairs the rules merged on their own", "",
           f"All {len(merged)} pairs were checked: {m['same']} same, {m['different']} different, "
           f"{m['unsure']} unsure."]
    if judged:
        out.append(f"Precision: {m['same']} of {judged} = {m['same'] / judged:.3f} (unsure left out).")
    wrong = [k for k in merged if answers[tuple(sorted((k["id_a"], k["id_b"])))] == "different"]
    for k in wrong:
        a, b = titles[tuple(sorted((k["id_a"], k["id_b"])))]
        out.append(f"- wrongly merged ({k['rule']}): {a} / {b}")
    out += ["", "## Pairs the rules left apart that look alike", "",
            "| Stratum | Checked | Same (missed merges) | Different | Unsure |",
            "|---|---|---|---|---|"]
    found = []
    for stratum in ("close", "loose"):
        ks = [k for k in key.values() if k["set"] == "near" and k["stratum"] == stratum]
        t = tally(ks)
        pop = ks[0]["population"] if ks else 0
        out.append(f"| {stratum} | {len(ks)} of {pop} | {t['same']} | {t['different']} | {t['unsure']} |")
        found += [k for k in ks if answers[tuple(sorted((k["id_a"], k["id_b"])))] == "same"]
    out += ["", f"Missed merges found: {len(found)}. These are counts in a sample, "
            "not estimates for every near pair."]
    for k in found:
        a, b = titles[tuple(sorted((k["id_a"], k["id_b"])))]
        out.append(f"- missed: {a} / {b}")
    with open(REPORT, "w", encoding="utf-8") as fh:
        fh.write("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--sample", action="store_true", help="draw the sample (once)")
    sample() if p.parse_args().sample else score()
