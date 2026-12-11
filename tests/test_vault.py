"""Tests against the committed vault. Needs only Python 3 and the relate command.

    python3 -m unittest discover tests

The vault is copied to a temporary folder first, as a fresh clone has it (notes
only), so the tests never write to vault/. Every query is run through
scripts/shelf and checked two ways: against a fixed expected result, and
against the same answer worked out in plain Python from the notes themselves
(tests/notes.py), which shares no code with the build or the queries.
"""
import collections
import hashlib
import importlib.machinery
import importlib.util
import math
import os
import re
import shutil
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import notes  # noqa: E402

SLUG = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
MODEL_TAG = "primary (model-tagged, from the White sample)"
# what a note may hold: citation metadata, links, and the build's own bookkeeping
ALLOWED = {
    "Source": {"type", "name", "author", "title", "year", "role", "capture_method", "complete", "on_shelf",
               "CITES", "CITES_UNVERIFIED", "IS"},
    "Work": {"type", "name", "title", "year", "first_year", "kind", "primary", "place", "publisher", "records",
             "flags", "BY", "IN"},
    "Author": {"type", "name", "display"},
    "Container": {"type", "name", "title"},
    "Premise": {"type", "name", "statement", "RESTS_ON"},
}
LINKS = {"CITES": "Work", "CITES_UNVERIFIED": "Work", "IS": "Work", "BY": "Author", "IN": "Container",
         "RESTS_ON": "Source"}

TMP = VAULT = SHELF = FACTS = None
BEFORE = {}


def digest(folder):
    out = {}
    for base, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for f in files:
            if f.endswith(".md"):
                p = os.path.join(base, f)
                with open(p, "rb") as fh:
                    out[os.path.relpath(p, folder)] = hashlib.sha256(fh.read()).hexdigest()
    return out


def setUpModule():
    global TMP, VAULT, SHELF, FACTS
    TMP = tempfile.mkdtemp(prefix="shelf-test-")
    VAULT = os.path.join(TMP, "vault")
    shutil.copytree(os.path.join(ROOT, "vault"), VAULT, ignore=shutil.ignore_patterns(".relate*"))
    BEFORE.update(digest(VAULT))
    FACTS = notes.Shelf(VAULT)
    os.environ["SHELF_VAULT"] = VAULT
    # the judge's command, loaded as a module so each query is one relate call
    loader = importlib.machinery.SourceFileLoader("shelf", os.path.join(ROOT, "scripts", "shelf"))
    SHELF = importlib.util.module_from_spec(importlib.util.spec_from_loader("shelf", loader))
    loader.exec_module(SHELF)


def tearDownModule():
    shutil.rmtree(TMP, ignore_errors=True)


def q(name, **params):
    return SHELF.from_file(name, **params)


def captured():
    return sorted(s for s in FACTS.sources if FACTS.cites[s])


def title(w):
    return FACTS.works[w]["title"]


class A_Store(unittest.TestCase):

    def test_counts_match_notes(self):
        rows = SHELF.query("MATCH (n) RETURN labels(n)[0] AS label, count(*) AS n;", {})
        got = {r["label"]: r["n"] for r in rows if r["label"] in ALLOWED}
        self.assertEqual(got, {k: len(v) for k, v in FACTS.notes.items()})
        rows = SHELF.query("MATCH ()-[r]->() RETURN type(r) AS t, count(*) AS n;", {})
        want = collections.Counter()
        for label, ns in FACTS.notes.items():
            for d in ns.values():
                for k in LINKS:
                    want[k] += len(d.get(k, []))
        self.assertEqual({r["t"]: r["n"] for r in rows}, {k: v for k, v in want.items() if v})

    def test_fixed_counts(self):
        self.assertEqual(len(FACTS.sources), 15)
        self.assertEqual(captured(), ["calloway-2006", "dowd-1992", "ethridge-2010", "furstenberg-2008",
                                      "white-1991"])
        self.assertFalse(FACTS.complete("white-1991"))

    def test_slugs_are_safe_and_match_file_names(self):
        for label, ns in FACTS.notes.items():
            for name, d in ns.items():
                self.assertRegex(name, SLUG)
                self.assertLessEqual(len(name), 120)
                self.assertEqual(d["_file"], name)
            files = [f for f in os.listdir(os.path.join(VAULT, label)) if f.endswith(".md") and f != "index.md"]
            self.assertEqual(len(files), len(ns), f"{label}: two notes share a name")

    def test_links_resolve(self):
        for label, ns in FACTS.notes.items():
            for d in ns.values():
                for k, want in LINKS.items():
                    for item in d.get(k, []):
                        got_label, name = notes.target(item)
                        self.assertEqual(got_label, want)
                        self.assertIn(name, FACTS.notes[want], f"{d['name']} {k} -> missing {name}")

    def test_metadata_only(self):
        for label, ns in FACTS.notes.items():
            for d in ns.values():
                extra = set(d) - ALLOWED[label] - {"_file"}
                self.assertFalse(extra, f"{label}/{d['name']} has {extra}")
                for item in d.get("BY", []):
                    if isinstance(item, dict):
                        self.assertEqual(set(item), {"role", "target"})
                        self.assertEqual(item["role"], "editor")
            self.assertTrue(all(set(d) & {"raw", "text", "note", "notes"} == set() for d in ns.values()))

    def test_every_source_is_one_work(self):
        self.assertEqual(len(set(FACTS.is_.values())), len(FACTS.sources))

    def test_sources_command(self):
        rows = SHELF.query("MATCH (s:Source) OPTIONAL MATCH (s)-[:CITES|CITES_UNVERIFIED]->(w) "
                           "RETURN s.name AS name, count(w) AS works;", {})
        self.assertEqual({r["name"]: r["works"] for r in rows},
                         {s: len(FACTS.cites[s]) for s in FACTS.sources})


class B_Shared(unittest.TestCase):

    def expected(self, n):
        out = []
        for w, srcs in FACTS.cited_by.items():
            if len(srcs) >= n:
                by = sorted(srcs)
                out.append((title(w), FACTS.works[w].get("first_year"), len(by), tuple(by),
                            tuple(s for s in by if FACTS.cites[s][w] == "CITES_UNVERIFIED"),
                            any(not FACTS.complete(s) for s in by)))
        return sorted(out, key=lambda r: (-r[2], len(r[4]), r[1] if r[1] is not None else math.inf, r[0]))

    def test_agrees_with_python(self):
        for n in (2, 3, 4):
            rows = q("shared", n=n)
            got = [(r["title"], r.get("first_published"), r["sources"], tuple(r["cited_by"]),
                    tuple(r["unverified"]), r["status"].startswith("INCOMPLETE")) for r in rows]
            self.assertEqual(sorted(got, key=str), sorted(self.expected(n), key=str), f"shared {n}")

    def test_fixed(self):
        rows = q("shared", n=3)
        self.assertEqual(len(rows), 4)
        mg = [r for r in rows if r["title"].startswith("The Middle Ground")]
        self.assertEqual(len(mg), 1)
        self.assertEqual(mg[0]["cited_by"], ["calloway-2006", "ethridge-2010", "furstenberg-2008"])
        self.assertEqual(len(q("shared", n=2)), 48)

    def test_counts_are_minimums(self):
        for r in q("shared", n=2):
            self.assertIn("at least", r["status"])
            if "white-1991" in r["cited_by"]:
                self.assertTrue(r["status"].startswith("INCOMPLETE: white-1991"))


class C_Couple(unittest.TestCase):

    def expected(self, a, b):
        A, B = set(FACTS.cites[a]), set(FACTS.cites[b])
        k = len(A & B)
        whole = FACTS.complete(a) and FACTS.complete(b)

        def cites(x, y):
            if FACTS.is_[y] in FACTS.cites[x]:
                return "yes"
            return "not found" if FACTS.complete(x) else "NOT KNOWN"

        return {"shared": str(k) if whole else f"at least {k}" if k else "NOT KNOWN",
                "score": round(k / math.sqrt(len(A) * len(B)), 4) if (k or whole) else None,
                "works_a": len(A), "works_b": len(B), "a_cites_b": cites(a, b), "b_cites_a": cites(b, a),
                "incomplete": not whole, "titles": sorted(title(w) for w in A & B)}

    def check(self, a, b):
        (r,) = q("couple", a=a, b=b)
        want = self.expected(a, b)
        got = {k: r.get(k) for k in want if k not in ("incomplete", "titles")}
        got["incomplete"] = r["status"].startswith("INCOMPLETE")
        got["titles"] = sorted(r["titles"])
        if want["score"] is not None and got["score"] is not None:
            self.assertAlmostEqual(got.pop("score"), want.pop("score"), places=4, msg=f"{a} {b}")
        self.assertEqual(got, want, f"couple {a} {b}")
        return r

    def test_agrees_with_python(self):
        sources = sorted(FACTS.sources)
        pairs = [(a, b) for i, a in enumerate(sources) for b in sources[i + 1:]
                 if FACTS.cites[a] or FACTS.cites[b]]
        empty = [s for s in sources if not FACTS.cites[s]]
        pairs += [(empty[0], empty[1]), (empty[-1], empty[0])]
        for a, b in pairs:
            self.check(a, b)

    def test_fixed(self):
        r = self.check("dowd-1992", "white-1991")
        self.assertEqual(r["shared"], "at least 12")
        self.assertEqual(r["a_cites_b"], "not found")
        self.assertEqual(r["b_cites_a"], "NOT KNOWN")
        self.assertTrue(r["status"].startswith("INCOMPLETE: white-1991"))
        r = self.check("calloway-2006", "dowd-1992")
        self.assertEqual(r["status"], "complete")
        self.assertEqual(r["shared"], "11")

    def test_no_absence_claim_about_a_partial_list(self):
        for a in captured():
            for b in ("white-1991", "taylor-2010"):
                if a == b:
                    continue
                (r,) = q("couple", a=a, b=b)
                self.assertNotEqual(r["b_cites_a"], "not found")
                self.assertTrue(r["status"].startswith("INCOMPLETE"))
        (r,) = q("couple", a="taylor-2010", b="witgen-2012")
        self.assertEqual(r["shared"], "NOT KNOWN")
        self.assertIsNone(r.get("score"))


class D_Path(unittest.TestCase):

    def graph(self):
        adj = collections.defaultdict(set)
        for s, got in FACTS.cites.items():
            for w, kind in got.items():
                adj[("Source", s)].add((("Work", w), kind))
                adj[("Work", w)].add((("Source", s), kind))
        for s, w in FACTS.is_.items():
            adj[("Source", s)].add((("Work", w), "IS"))
            adj[("Work", w)].add((("Source", s), "IS"))
        return adj

    def distance(self, a, b, adj, limit=8):
        seen, frontier = {a}, [a]
        for d in range(1, limit + 1):
            nxt = []
            for x in frontier:
                for y, _ in adj[x]:
                    if y == b:
                        return d
                    if y not in seen:
                        seen.add(y)
                        nxt.append(y)
            frontier = nxt
        return None

    def node(self, name):
        return ("Source", name) if name in FACTS.sources else ("Work", name)

    def check(self, a, b):
        adj = self.graph()
        rows = q("path", a=a, b=b)
        want = self.distance(self.node(a), self.node(b), adj)
        if want is None:
            self.assertEqual(len(rows), 1)
            self.assertTrue(rows[0]["chain"].startswith("NOT KNOWN"))
            self.assertTrue(rows[0]["status"].startswith("INCOMPLETE"))
            return rows
        titles = collections.defaultdict(set)
        for label, ns in (("Source", FACTS.sources), ("Work", FACTS.works)):
            for n, d in ns.items():
                titles[d["title"]].add((label, n))
        for r in rows:
            self.assertEqual(r["steps"], want, f"path {a} {b}")
            parts = re.split(r" (-[A-Z_]+-> |<-[A-Z_]+- )", r["chain"])
            names, arrows = parts[0::2], parts[1::2]
            self.assertEqual(len(arrows), want)
            self.assertIn(self.node(a), titles[names[0]])
            self.assertIn(self.node(b), titles[names[-1]])
            # every step is a link in the notes, in the direction shown
            for x, arrow, y in zip(names, arrows, names[1:]):
                kind = arrow.strip().strip("<->")
                src, dst = (x, y) if arrow.strip().endswith("->") else (y, x)
                self.assertTrue(any(n1[0] == "Source" and (n2, kind) in adj[n1]
                                    for n1 in titles[src] for n2 in titles[dst]),
                                f"no {kind} from {src!r} to {dst!r}")
            unverified = sum(1 for x in arrows if "CITES_UNVERIFIED" in x)
            self.assertEqual(r["unverified_steps"], unverified)
        return rows

    def test_agrees_with_python(self):
        for a, b in (("ethridge-2010", "dowd-2002"), ("dowd-1992", "white-1991"),
                     ("calloway-2006", "furstenberg-2008"), ("taylor-2010", "witgen-2012"),
                     ("adair-1966-adairs-history-american-indians", "white-1991")):
            self.check(a, b)

    def test_unverified_links_are_paths_too(self):
        only = sorted(w for w, got in ((w, FACTS.cited_by[w]) for w in FACTS.cited_by)
                      if got == {"white-1991"} and FACTS.cites["white-1991"][w] == "CITES_UNVERIFIED")
        rows = self.check(only[0], "dowd-1992")
        self.assertGreaterEqual(rows[0]["unverified_steps"], 1)

    def test_fixed(self):
        rows = self.check("ethridge-2010", "dowd-2002")
        self.assertEqual(rows[0]["steps"], 4)
        self.assertTrue(rows[0]["status"].startswith("INCOMPLETE: dowd-2002"))


class E_Foundations(unittest.TestCase):

    def expected(self, before):
        out = []
        for w, srcs in FACTS.cited_by.items():
            y = FACTS.works[w].get("first_year")
            if y is not None and y < before and len(srcs) >= 2:
                out.append((title(w), MODEL_TAG if FACTS.works[w]["primary"] else None, y, len(srcs),
                            tuple(sorted(srcs)), any(not FACTS.complete(s) for s in srcs)))
        return sorted(out, key=lambda r: (-r[3], r[2], r[0]))

    def test_agrees_with_python(self):
        # 1775 and 1904 are first years of shared works, so a wrong boundary shows
        for before in (1775, 1800, 1904, 1950, 2100):
            rows = q("foundations", before=before)
            got = [(r["title"], r.get("material"), r["first_published"], r["sources"], tuple(r["cited_by"]),
                    r["status"].startswith("INCOMPLETE")) for r in rows]
            self.assertEqual(got, self.expected(before), f"foundations {before}")

    def test_fixed(self):
        rows = q("foundations", before=1950)
        self.assertEqual(len(rows), 15)
        self.assertEqual((rows[0]["title"], rows[0]["first_published"], rows[0]["sources"], rows[0].get("material")),
                         ("Adair's History of the American Indians, 1775", 1775, 3, None))
        self.assertFalse({r.get("material") for r in rows} - {None, MODEL_TAG})


class F_Solo(unittest.TestCase):

    def test_agrees_with_python(self):
        full = sum(FACTS.complete(s) for s in FACTS.sources)
        rows = {r["source"]: r for r in q("solo")}
        self.assertEqual(set(rows), set(FACTS.sources))
        for s, got in FACTS.cites.items():
            r = rows[s]
            alone = sum(1 for w in got if FACTS.cited_by[w] == {s})
            self.assertEqual(r["works_captured"], len(got))
            if not got:
                self.assertEqual(r["cited_by_no_other"], "NOT KNOWN")
                self.assertTrue(r["status"].startswith("INCOMPLETE"))
                continue
            self.assertEqual(int(r["cited_by_no_other"]), alone)
            self.assertAlmostEqual(r["percent"], round(100 * alone / len(got), 1), places=1)
            if FACTS.complete(s):
                self.assertIn(f"({full} full)", r["status"])
            else:
                self.assertEqual(r["status"], "INCOMPLETE: partial list")

    def test_works_agree_with_python(self):
        for s in captured():
            rows = q("solo_works", source=s)
            want = sorted(title(w) for w in FACTS.cites[s] if FACTS.cited_by[w] == {s})
            self.assertEqual(sorted(r["title"] for r in rows), want, s)
            if not FACTS.complete(s):
                self.assertTrue(all(r["status"].startswith("INCOMPLETE") for r in rows))

    def test_fixed(self):
        rows = {r["source"]: r for r in q("solo")}
        self.assertEqual(rows["white-1991"]["status"], "INCOMPLETE: partial list")
        self.assertEqual(rows["taylor-2010"]["cited_by_no_other"], "NOT KNOWN")
        (r,) = q("solo_works", source="taylor-2010")
        self.assertEqual(r["title"], "NOT KNOWN")


class G_Thin(unittest.TestCase):
    """thin on the committed premises, and on a copy with two made-up premises
    whose sources are captured, so that the overlap scores are exercised too."""

    @staticmethod
    def expected(facts):
        out = {}
        for name, d in facts.notes.get("Premise", {}).items():
            srcs = sorted(notes.target(x)[1] for x in d.get("RESTS_ON", []))
            lines, scores = [], []
            for i, a in enumerate(srcs):
                for b in srcs[i + 1:]:
                    na, nb = len(facts.cites[a]), len(facts.cites[b])
                    if not na or not nb:
                        lines.append(f"{a} and {b}: NOT KNOWN, {a if not na else b} has no citations captured")
                        continue
                    k = len(set(facts.cites[a]) & set(facts.cites[b]))
                    score = round(k / math.sqrt(na * nb), 4)
                    scores.append(score)
                    full = facts.complete(a) and facts.complete(b)
                    lines.append(f"{a} and {b}: {'' if full else 'at least '}{k} shared, score {score}")
            if len(srcs) == 0:
                status = "rests on no source"
            elif len(srcs) == 1:
                status = "one source"
            elif any("NOT KNOWN" in x for x in lines):
                status = "INCOMPLETE: not every source is captured, so how far they share reading is not known"
            elif any(not facts.complete(x) for x in srcs):
                status = "INCOMPLETE: " + [x for x in srcs if not facts.complete(x)][0] + \
                    " is a partial list; shared counts are minimums"
            else:
                status = "complete"
            out[name] = (d["statement"], len(srcs), srcs, sorted(lines), max(scores) if scores else None, status)
        return out

    def got(self):
        return {r["premise"]: (r["statement"], r["sources"], r["rests_on"], sorted(r["overlap"]),
                               r.get("highest_score"), r["status"]) for r in q("thin")}

    def test_agrees_with_python(self):
        self.assertEqual(self.got(), self.expected(FACTS))

    def test_scores_on_captured_sources(self):
        global VAULT, FACTS
        saved = VAULT, FACTS
        other = os.path.join(TMP, "with-made-up-premises")
        shutil.copytree(VAULT, other, ignore=shutil.ignore_patterns(".relate*"))
        os.makedirs(os.path.join(other, "Premise"), exist_ok=True)
        for name, srcs in (("test-two-captured", ["dowd-1992", "white-1991"]),
                           ("test-three-captured", ["calloway-2006", "dowd-1992", "furstenberg-2008"])):
            with open(os.path.join(other, "Premise", name + ".md"), "w", encoding="utf-8") as fh:
                fh.write(f"---\ntype: Premise\nname: {name}\nstatement: A made-up premise for a test.\nRESTS_ON:\n"
                         + "".join(f'  - "[[Source/{s}]]"\n' for s in srcs) + "---\n")
        try:
            SHELF.VAULT = other
            FACTS = notes.Shelf(other)
            got, want = self.got(), self.expected(FACTS)
            self.assertEqual(got, want)
            self.assertEqual(got["test-two-captured"][4], 0.092)
            self.assertEqual(got["test-two-captured"][5],
                             "INCOMPLETE: white-1991 is a partial list; shared counts are minimums")
            self.assertEqual(got["test-three-captured"][5], "complete")
        finally:
            SHELF.VAULT = saved[0]
            VAULT, FACTS = saved


class Z_ReadOnly(unittest.TestCase):

    def test_queries_leave_notes_unchanged(self):
        self.assertEqual(digest(VAULT), BEFORE)


if __name__ == "__main__":
    unittest.main()
