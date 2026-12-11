#!/usr/bin/env python3
"""What plain title matching finds, beside what the graph finds.

Owner only: reads the private data/ folder and work/graph.json from the last build.
Writes eval/baseline.md, which holds counts and titles only. Does not use Relate.

Every method starts from the same loaded records.
  exact       two records are one work when their title strings are identical
  normalised  the same, ignoring case, punctuation, accents and a leading article
  automatic   the merge rules, without the hand-reviewed pairs
  graph       the published graph: merge rules plus the reviewed pairs
"""
import collections
import itertools
import json
import os
import sys

sys.dont_write_bytecode = True
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "build"))
import build            # noqa: E402
import merge as merging  # noqa: E402
import records as recs  # noqa: E402


def by_key(records, key):
    groups = collections.defaultdict(list)
    for r in records:
        groups[key(r)].append(r["id"])
    return list(groups.values())


def measure(groups, year_of):
    """groups: lists of record ids, one list per work"""
    cites = [sorted({i.split("#")[0] for i in g}) for g in groups]
    links = {(x, y) for g in groups for x, y in itertools.combinations(sorted(g), 2)
             if x.split("#")[0] != y.split("#")[0]}
    pairs = collections.Counter(p for c in cites for p in itertools.combinations(c, 2))
    solo = collections.Counter(c[0] for c in cites if len(c) == 1)
    old = sum(1 for g, c in zip(groups, cites) if len(c) > 1 and (year_of(g) or 9999) < 1950)
    return {"works": len(groups), "two": sum(len(c) >= 2 for c in cites), "three": sum(len(c) >= 3 for c in cites),
            "pairs": pairs, "solo": solo, "links": links, "old": old}


def main():
    records, _, _ = recs.load(os.path.join(ROOT, "data"))
    by_id = {r["id"]: r for r in records}
    ids = lambda clusters: [g for g in ([r["id"] for r in c if r["source"]] for c in clusters) if g]  # noqa: E731
    everything = records + build.source_records()

    def edition(g):                         # plain matching only has the cited year
        return min((by_id[i]["year"] for i in g if by_id[i]["year"]), default=None)

    def first(g):                           # the graph also has original years
        return min((y for i in g for y in (by_id[i]["year"], by_id[i]["orig_year"])
                    if y and "ocr-digit-suspect" not in by_id[i]["flags"]), default=None)

    final = ids(merging.merge(everything, build.read_decisions())[0])
    m = {"exact": measure(by_key(records, lambda r: r["title"]), edition),
         "normalised": measure(by_key(records, lambda r: merging.norm(r["title"])), edition),
         "automatic": measure(ids(merging.merge(everything)[0]), first),
         "graph": measure(final, first)}

    # the published numbers must be the vault's numbers
    with open(os.path.join(ROOT, "work", "graph.json"), encoding="utf-8") as fh:
        g = json.load(fh)
    cited = collections.Counter(e["b"] for e in g["cites"] + g["cites_unverified"])
    built = (len(cited), sum(n >= 2 for n in cited.values()), sum(n >= 3 for n in cited.values()))
    if built != (m["graph"]["works"], m["graph"]["two"], m["graph"]["three"]):
        raise SystemExit(f"work/graph.json is out of date: {built}; run build/build.py")

    names = list(m)
    out = ["# Title matching compared with the graph", "",
           f"All four methods start from the same {len(records)} loaded records. Written by `eval/baseline.py`, "
           "which reads private data, so it cannot be rerun from a clone.", "",
           "- **Exact title**: identical title strings.",
           "- **Normalised title**: identical after removing case, punctuation, accents and a leading article.",
           "- **Merge rules**: surname and title rules, no hand review.",
           "- **Graph**: merge rules plus the pairs reviewed by hand. This is what `vault/` holds.", "",
           "| | Exact title | Normalised title | Merge rules | Graph |", "|---|---|---|---|---|"]

    def row(label, f):
        out.append(f"| {label} | " + " | ".join(str(f(m[n])) for n in names) + " |")

    row("Distinct works", lambda x: x["works"])
    row("`shared 2`: works in two or more sources", lambda x: x["two"])
    row("`shared 3`: works in three or more sources", lambda x: x["three"])
    row("`foundations`: shared works first published before 1950", lambda x: x["old"])
    row("`couple`, `path`: source pairs (of 10) with any shared work", lambda x: len(x["pairs"]))
    sources = sorted({r["source"] for r in records})
    for a, b in itertools.combinations(sources, 2):
        row(f"`couple {a} {b}`", lambda x: x["pairs"][(a, b)])
    for s in sources:
        row(f"`solo`: works only {s} cites", lambda x: x["solo"][s])
    row("Cross-source record pairs joined", lambda x: len(x["links"]))
    row("of those, also joined in the graph", lambda x: len(x["links"] & m["graph"]["links"]))
    row("joined in the graph but missed here", lambda x: len(m["graph"]["links"] - x["links"]))

    out += ["", "## Titles that match but are not joined in the graph", ""]
    wrong = sorted(m["normalised"]["links"] - m["graph"]["links"])
    for a, b in wrong:
        out.append(f"- {by_id[a]['title']} ({build.people_text(by_id[a]) or 'no name'}, {by_id[a]['year']}) and "
                   f"{by_id[b]['title']} ({build.people_text(by_id[b]) or 'no name'}, {by_id[b]['year']})")
    if not wrong:
        out.append("None.")
    out += ["", "The graph is not a perfect answer key: it is the method being compared. "
            "White's list is a partial sample, mostly unverified, so its counts are minimums."]
    with open(os.path.join(ROOT, "eval", "baseline.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
