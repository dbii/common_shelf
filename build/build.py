#!/usr/bin/env python3
"""Build vault/ from data/. Owner only: data/ is private.

    python3 build/build.py            # rebuild vault/ from scratch
    python3 build/build.py --dry-run  # everything except writing the vault

Writes build/review.tsv (pairs that may be the same work; answer 'same' or
'different' in the first column and rebuild), work/graph.json and
work/quarantine.tsv. Standard library only.
"""
import collections
import csv
import difflib
import json
import os
import re
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import merge as merging          # noqa: E402
import records as recs           # noqa: E402
from shelf_sources import SOURCES  # noqa: E402

VAULT = os.path.join(ROOT, "vault")
REVIEW = os.path.join(HERE, "review.tsv")
HAND_VERIFIED = os.path.join(HERE, "hand-verified.tsv")
GRAPH = os.path.join(ROOT, "work", "graph.json")
QUARANTINE = os.path.join(ROOT, "work", "quarantine.tsv")
RELATE = shutil.which("relate") or os.path.expanduser("~/.local/bin/relate")
REVIEW_HEAD = ["decision", "reason", "id_a", "author_a", "title_a", "year_a",
               "id_b", "author_b", "title_b", "year_b"]
STOP = {"the", "a", "an", "of", "and", "in", "on", "to", "for", "with", "from", "by", "at"}


def read_decisions():
    if not os.path.exists(REVIEW):
        return {}
    with open(REVIEW, encoding="utf-8", newline="") as fh:
        return {(r["id_a"], r["id_b"]): r["decision"].strip().lower()
                for r in csv.DictReader(fh, delimiter="\t")
                if r["decision"].strip().lower() in ("same", "different")}


def read_hand_verified():
    """(source, work) pairs the owner confirmed by finding the citation in the book."""
    if not os.path.exists(HAND_VERIFIED):
        return []
    with open(HAND_VERIFIED, encoding="utf-8", newline="") as fh:
        return [(r["source"].strip(), r["work"].strip())
                for r in csv.DictReader(fh, delimiter="\t") if r["source"].strip()]


def people_text(r):
    return "; ".join(p["display"] for p in r["authors"] + r["editors"])


def write_review(review, decisions, by_id):
    rows = [["", why, a["id"], people_text(a), a["title"], a["year"] or "",
             b["id"], people_text(b), b["title"], b["year"] or ""] for a, b, why in review]
    for (x, y), d in sorted(decisions.items()):
        if x in by_id and y in by_id:
            a, b = by_id[x], by_id[y]
            rows.append([d, "reviewed", x, people_text(a), a["title"], a["year"] or "",
                         y, people_text(b), b["title"], b["year"] or ""])
    rows.sort(key=lambda r: (r[2], r[6]))
    with open(REVIEW, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, delimiter="\t", lineterminator="\n")
        w.writerow(REVIEW_HEAD)
        w.writerows(rows)


def source_records():
    """Each source as a record, so that it finds its own Work in the citations."""
    out = []
    for s in SOURCES:
        out.append({"id": "shelf#" + s["name"], "source": None, "type": s["type"], "title": s["title"],
                    "year": s["year"], "orig_year": None, "authors": recs.people(s["author"], "bibtex"), "editors": [],
                    "place": None, "publisher": None, "container": None, "primary": False,
                    "flags": [], "verified": True})
    return out


def tokens(r):
    return set(re.findall(r"[a-z]+", recs.ascii_fold(r["title"]).lower()))


def misreadings(r, cluster, freq):
    """How many words of this title look like a misreading of a commoner word in
    another record of the same work ("Midale" beside "Middle"), plus stray marks."""
    others = set().union(*(tokens(x) for x in cluster if x is not r)) if len(cluster) > 1 else set()
    n = sum(1 for t in tokens(r) - others if len(t) > 2 and any(
        freq[o] > freq[t] and abs(len(o) - len(t)) <= 1
        and difflib.SequenceMatcher(None, t, o).ratio() >= .7 for o in others))
    stray = re.search(r"\b\d+- [A-Z]|^\d [A-Z]|,'$|\[\(|\b[a-z]'[a-z]{4}|\b\d \d{2,3}\b", r["title"])
    return n + bool(stray)


def best(cluster, freq):
    """The record whose wording the Work takes: a citation before a shelf entry,
    fewest flags, has a name, fewest misreadings, longest title, then input order."""
    return min(enumerate(cluster), key=lambda x: (
        x[1]["source"] is None, len(x[1]["flags"]), not (x[1]["authors"] or x[1]["editors"]),
        misreadings(x[1], cluster, freq), -len(x[1]["title"]), x[0]))[1]


def work_slug(r):
    who = (r["authors"] or r["editors"] or [None])[0]
    words = [w for w in re.split(r"[-]+", recs.slugify(r["title"])) if w]
    if len([w for w in words if w not in STOP]) >= 2:
        words = [w for w in words if w not in STOP]
    parts = [recs.slugify(who["surname"])] if who else []
    if r["year"]:
        parts.append(str(r["year"]))
    return "-".join(p for p in parts + words[:4] if p)


def build_graph(clusters):
    works, authors, containers = [], {}, {}
    rels = collections.defaultdict(set)
    used, collisions = {}, []
    freq = collections.Counter(t for c in clusters for r in c for t in tokens(r))
    for cluster in clusters:
        b = best(cluster, freq)
        base = slug = work_slug(b)
        n = 1
        while slug in used:
            n += 1
            slug = f"{base}-{chr(96 + n)}"
        if slug != base:
            collisions.append((slug, b["title"], used[base]))
        used[slug] = b["title"]
        cited = [r for r in cluster if r["source"]]

        def first(field):
            return b[field] or next((r[field] for r in cluster if r[field]), None)

        w = {"name": slug, "title": b["title"], "year": first("year"), "kind": b["type"],
             "primary": any(r["primary"] for r in cluster), "place": first("place"),
             "publisher": first("publisher"), "records": len(cited)}
        # the earliest edition any record mentions, so that a reprint is not taken for a new work
        years = [y for r in cluster for y in (r["year"], r["orig_year"])
                 if y and "ocr-digit-suspect" not in r["flags"]]
        if years:
            w["first_year"] = min(years)
        flags = sorted({f for r in cited for f in r["flags"]})
        if flags:
            w["flags"] = flags
        works.append({k: v for k, v in w.items() if v is not None})

        for role in ("authors", "editors"):
            named = b[role] or (next((r[role] for r in cluster if r[role]), [])
                                if not (b["authors"] or b["editors"]) else [])
            for p in named:
                # one spelling per slug; the first seen, in input order
                authors.setdefault(p["name"], {"name": p["name"], "display": p["display"]})
                rels["BY"].add((slug, p["name"], role[:-1]))
        c = first("container")
        if c and recs.slugify(c):
            key = recs.slugify(re.sub(r"^(The|A|An) ", "", c))[:80].strip("-")
            containers.setdefault(key, {"name": key, "title": c})
            rels["IN"].add((slug, key))
        for r in cluster:
            if r["source"] is None:
                rels["IS"].add((r["id"].split("#")[1], slug))
            else:
                rels["CITES" if r["verified"] else "CITES_UNVERIFIED"].add((r["source"], slug))
    # citations the owner found in the book count as verified
    sources = {s["name"] for s in SOURCES}
    slugs = {w["name"] for w in works}
    for src, work in read_hand_verified():
        if src not in sources or work not in slugs:
            raise SystemExit(f"build/hand-verified.tsv: no such {'source' if src not in sources else 'work'}"
                             f" in row {src}\t{work}")
        rels["CITES"].add((src, work))
    rels["CITES_UNVERIFIED"] -= rels["CITES"]      # one verified record is enough
    # an author credited twice on one work keeps the author role
    by = {}
    for w, a, role in sorted(rels["BY"]):
        by.setdefault((w, a), role)

    graph = {"sources": [{k: v for k, v in s.items() if k != "type"} for s in SOURCES],
             "works": works, "authors": [authors[k] for k in sorted(authors)],
             "containers": [containers[k] for k in sorted(containers)],
             "by": [{"a": w, "b": a, "role": role} for (w, a), role in sorted(by.items())]}
    for t in ("CITES", "CITES_UNVERIFIED", "IN", "IS"):
        graph[t.lower()] = [{"a": a, "b": b} for a, b in sorted(rels[t])]
    return graph, collisions


def check(graph):
    for label in ("sources", "works", "authors", "containers"):
        names = [n["name"] for n in graph[label]]
        dup = [n for n, c in collections.Counter(names).items() if c > 1]
        bad = [n for n in names if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", n) or len(n) > 120]
        if dup or bad:
            raise SystemExit(f"{label}: duplicate slugs {dup}, unsafe slugs {bad}")
    if len(graph["is"]) != len(SOURCES):
        raise SystemExit("every source must have exactly one IS")


def read_premises(vault):
    """The hand-written premise notes, {file name: text}. They are not built from
    data/, so a rebuild must carry them over."""
    folder = os.path.join(vault, "Premise")
    if not os.path.isdir(folder):
        return {}
    out = {}
    for f in sorted(os.listdir(folder)):
        if f.endswith(".md") and f != "index.md":
            with open(os.path.join(folder, f), encoding="utf-8") as fh:
                out[f] = fh.read()
    return out


def check_premises(premises, graph):
    sources = {s["name"] for s in graph["sources"]}
    for f, text in premises.items():
        m = re.search(r"^name: (\S+)$", text, re.M)
        if not m or m.group(1) + ".md" != f or not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", m.group(1)):
            raise SystemExit(f"Premise/{f}: name must be a slug matching the file name")
        links = re.findall(r"\[\[([A-Za-z]+)/([^\]]+)\]\]", text)
        if not links or any(label != "Source" or name not in sources for label, name in links):
            raise SystemExit(f"Premise/{f}: every link must be RESTS_ON an existing Source: {links}")


def relate(args, script=None):
    run = subprocess.run([RELATE, *args], input=script, text=True, capture_output=True,
                         env=dict(os.environ, RELATE_TELEMETRY="0"))
    if run.returncode:
        raise SystemExit(f"relate failed ({run.returncode}):\n{run.stdout}\n{run.stderr}")
    if run.stderr.strip():
        print(run.stderr, file=sys.stderr)
    return run.stdout


def write_vault(premises):
    if os.path.exists(VAULT):
        shutil.rmtree(VAULT)
    os.makedirs(VAULT)
    with open(os.path.join(HERE, "load.cypher"), encoding="utf-8") as fh:
        script = fh.read()
    print(relate(["query", "-d", VAULT, "--snapshot-format", "markdown", "--no-agent-mode",
                  "--fetch-params", "g=" + GRAPH], script))
    if premises:
        os.makedirs(os.path.join(VAULT, "Premise"), exist_ok=True)
        for f, text in premises.items():
            with open(os.path.join(VAULT, "Premise", f), "w", encoding="utf-8") as fh:
                fh.write(text)
        # one normal open, so Relate reads the notes and writes the folder's index
        out = relate(["query", "-d", VAULT, "--no-agent-mode", "MATCH (p:Premise) RETURN count(p) AS premises"])
        print(out.strip())
        if json.loads(out)["premises"] != len(premises):
            raise SystemExit("Relate did not read every premise note")


def main():
    records, quarantined, report = recs.load(os.path.join(ROOT, "data"))
    everything = records + source_records()
    decisions = read_decisions()
    clusters, review, merges = merging.merge(everything, decisions)
    by_id = {r["id"]: r for r in everything}
    write_review(review, decisions, by_id)
    graph, collisions = build_graph(clusters)
    check(graph)
    os.makedirs(os.path.dirname(GRAPH), exist_ok=True)
    with open(GRAPH, "w", encoding="utf-8") as fh:
        json.dump(graph, fh, ensure_ascii=False, indent=1)
    with open(QUARANTINE, "w", encoding="utf-8", newline="") as fh:
        csv.writer(fh, delimiter="\t").writerows(quarantined)

    for source, r in report.items():
        print(f"{source}: " + ", ".join(f"{k} {v}" for k, v in r.items()))
    print("quarantined by reason:", dict(collections.Counter(q[1] for q in quarantined)))
    cited = [c for c in clusters if any(r["source"] for r in c)]
    print(f"records {len(records)} -> cited works {len(cited)}; "
          f"records folded into another: {len(records) - len(cited)}; "
          f"works joining several records: {sum(sum(r['source'] is not None for r in c) > 1 for c in cited)}; "
          f"works in 2+ sources: {sum(len({r['source'] for r in c if r['source']}) > 1 for c in cited)}; "
          f"in 3+: {sum(len({r['source'] for r in c if r['source']}) > 2 for c in cited)}")
    print("merge reasons:", dict(collections.Counter(m[2] for m in merges)))
    print(f"pairs sent to review: {len(review)}; decided: {len(decisions)}")
    print(f"slug collisions suffixed: {len(collisions)}")
    for slug, a, b in collisions:
        print(f"   {slug}: {a!r} / {b!r}")
    print({k: len(v) for k, v in graph.items()})
    premises = read_premises(VAULT)
    check_premises(premises, graph)
    print(f"premise notes carried over: {len(premises)}")
    if "--dry-run" not in sys.argv:
        backup = os.path.join(ROOT, "work", "premises-backup")
        shutil.rmtree(backup, ignore_errors=True)
        os.makedirs(backup)
        for f, text in premises.items():
            with open(os.path.join(backup, f), "w", encoding="utf-8") as fh:
                fh.write(text)
        write_vault(premises)


if __name__ == "__main__":
    main()
