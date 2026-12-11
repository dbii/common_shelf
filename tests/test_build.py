"""The build is reproducible. Owner only: skipped when the private data/ folder is absent.

Builds the graph twice and a whole vault once, in a temporary folder, and checks
that the results agree with each other and with the committed vault/. Never
writes to vault/ or work/.
"""
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
sys.path.insert(0, HERE)
import notes  # noqa: E402


def files(vault):
    out = {}
    for base, dirs, names in os.walk(vault):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for f in names:
            p = os.path.join(base, f)
            rel = os.path.relpath(p, vault)
            if f.endswith(".md") and rel != "log.md":          # the log is dated
                with open(p, "rb") as fh:
                    out[rel] = fh.read()
    return out


@unittest.skipUnless(os.path.isdir(DATA), "owner only: needs the private data/ folder")
class Build(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, os.path.join(ROOT, "build"))
        import build
        import merge
        import records
        cls.build, cls.merge, cls.records = build, merge, records

    def graph(self):
        b = self.build
        recs, _, _ = self.records.load(DATA)
        clusters, _, _ = self.merge.merge(recs + b.source_records(), b.read_decisions())
        graph, _ = b.build_graph(clusters)
        b.check(graph)
        return graph

    def test_same_input_same_graph(self):
        self.assertEqual(json.dumps(self.graph(), sort_keys=True), json.dumps(self.graph(), sort_keys=True))

    def test_committed_vault_is_current(self):
        g = self.graph()
        shelf = notes.Shelf(os.path.join(ROOT, "vault"))
        self.assertEqual({w["name"]: w for w in g["works"]},
                         {n: {k: v for k, v in d.items() if k not in notes_only} for n, d in shelf.works.items()})
        cites = {(s, w) for s, got in shelf.cites.items() for w, k in got.items() if k == "CITES"}
        unverified = {(s, w) for s, got in shelf.cites.items() for w, k in got.items() if k == "CITES_UNVERIFIED"}
        self.assertEqual({(e["a"], e["b"]) for e in g["cites"]}, cites)
        self.assertEqual({(e["a"], e["b"]) for e in g["cites_unverified"]}, unverified)

    def test_same_input_same_vault(self):
        b = self.build
        tmp = tempfile.mkdtemp(prefix="shelf-build-")
        saved = b.VAULT, b.GRAPH
        try:
            b.VAULT, b.GRAPH = os.path.join(tmp, "vault"), os.path.join(tmp, "graph.json")
            with open(b.GRAPH, "w", encoding="utf-8") as fh:
                json.dump(self.graph(), fh, ensure_ascii=False, indent=1)
            b.write_vault(b.read_premises(os.path.join(ROOT, "vault")))
            built, committed = files(b.VAULT), files(os.path.join(ROOT, "vault"))
            self.assertEqual(sorted(built), sorted(committed))
            self.assertEqual([f for f in built if built[f] != committed[f]], [])
        finally:
            b.VAULT, b.GRAPH = saved
            shutil.rmtree(tmp, ignore_errors=True)


notes_only = {"type", "BY", "IN", "_file"}

if __name__ == "__main__":
    unittest.main()
