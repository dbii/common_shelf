"""Decide which citation records are the same work.

Merges automatically only when a surname and the normalised title agree, or
when a long title agrees exactly and no surname disagrees. Everything weaker
is written to a review list and left unmerged. Deterministic: no randomness,
every loop runs in a fixed order.
"""
import difflib
import re

from records import ascii_fold

PARTS = {"article", "chapter"}
NEVER_AUTO = {"title-suspect", "no-year", "no-publisher-clause", "no-journal",
              "short-title", "quoted-unclassified", "unclosed-quote"}
GENERIC = {"introduction", "journal", "papers", "letters", "preface", "appendix",
           "conclusion", "correspondence", "documents", "diary", "bouquet papers"}
DISTINCTIVE_WORDS = 5


def norm(s):
    s = ascii_fold(s.replace("–", "-").replace("—", "-")).lower()
    s = s.replace("'", "").replace("archac", "archae")
    s = re.sub(r"(?<=[a-z])- (?=[a-z])", "", s)          # word split across lines
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"^(the|a|an) ", "", s.strip())


def split_title(title):
    """(main, subtitle), both normalised; trailing dates are not part of main"""
    t = re.sub(r"[,.]? \d+ vols?\.?$", "", title)
    m = re.match(r"^(.{3,}?)[:?] *(.*)$", t)
    main, sub = (m.group(1), m.group(2)) if m else (t, "")
    main = re.sub(r"(,| from)? *(1[4-9]\d\d)\s*[-–to ]+\s*(1[4-9]\d\d|\d\d)$", "", main)
    return norm(main), norm(sub)


def volume(title):
    m = re.search(r"\b(?:vol(?:ume)?|pt|part)s?\.? ([0-9ivxl]+)\b", title.lower())
    return m.group(1) if m else None


def ratio(a, b):
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return sm.ratio() if sm.real_quick_ratio() > .75 and sm.quick_ratio() > .75 else 0.0


def prepare(r):
    main, sub = split_title(r["title"])
    return dict(r, full=norm(re.sub(r"[,.]? \d+ vols?\.?$", "", r["title"])), main=main, sub=sub,
                names={p["key"] for p in r["authors"] + r["editors"]}, vol=volume(r["title"]),
                part=r["type"] in PARTS)


def compare(a, b):
    """('merge'|'review'|None, reason)"""
    shared = bool(a["names"] & b["names"])
    conflict = bool(a["names"] and b["names"] and not shared)
    same_full = a["full"].replace(" ", "") == b["full"].replace(" ", "")
    same_main = a["main"].replace(" ", "") == b["main"].replace(" ", "") and bool(a["main"])
    words = len(a["full"].split())
    mwords = len(a["main"].split())
    generic = a["full"] in GENERIC or b["full"] in GENERIC

    verdict = reason = None
    if shared and same_full and (words >= 2 or a["year"] == b["year"]) and not generic:
        verdict, reason = "merge", "surname and full title agree"
    elif shared and same_main and not generic:
        if a["sub"] and b["sub"] and ratio(a["sub"], b["sub"]) < .6 and not (
                a["sub"].startswith(b["sub"]) or b["sub"].startswith(a["sub"])):
            verdict, reason = "review", "surname and main title agree, subtitles differ"
        elif mwords >= 3 or a["year"] == b["year"]:
            verdict, reason = "merge", "surname and main title agree"
        else:
            verdict, reason = "review", "surname and a short main title agree, years differ"
    elif same_full and not conflict and words >= DISTINCTIVE_WORDS:
        verdict, reason = "merge", "long title agrees exactly, a name is missing"
    elif same_full and conflict and words >= 3 and not generic:
        verdict, reason = "review", "titles agree, names differ"
    elif same_full and not conflict and words >= 2 and not generic:
        verdict, reason = "review", "short title agrees, a name is missing"
    elif same_main and mwords >= 3 and not generic:
        verdict, reason = "review", "main title agrees, names differ or are missing"
    elif not conflict:
        x, y = sorted((a["full"], b["full"]), key=len)
        if shared and len(x.split()) >= 3 and y.startswith(x + " "):
            verdict, reason = "review", "surname agrees, one title begins with the other"
        elif len(x.split()) >= 3:
            need = .80 if shared else .88
            r = ratio(a["full"], b["full"])
            if r < need and shared and min(mwords, len(b["main"].split())) >= 3:
                r = max(r, ratio(a["main"], b["main"]) if ratio(a["main"], b["main"]) >= .88 else 0)
            if r >= need:
                verdict, reason = "review", f"titles similar ({r:.2f})" + (", surname agrees" if shared else ", a name is missing")
    if verdict is None:
        return None, None

    if a["part"] != b["part"]:
        # a chapter or article and a book are different works
        loose = {"other", "unpublished"}
        if a["type"] in loose or b["type"] in loose:
            return "review", reason + "; record types differ"
        return (None, None) if not same_full else ("review", reason + "; one is a part, one a whole book")
    if verdict == "merge":
        if a["vol"] != b["vol"] and a["vol"] and b["vol"]:
            return "review", reason + "; volume numbers differ"
        bad = (set(a["flags"]) | set(b["flags"])) & NEVER_AUTO
        if bad:
            return "review", reason + "; flagged " + ",".join(sorted(bad))
        if "unpublished" in (a["type"], b["type"]) and a["type"] != b["type"]:
            return "review", reason + "; one is unpublished"
    return verdict, reason


def components(n, edges):
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            i = parent[i]
        return i

    for i, j, _ in edges:
        ri, rj = find(i), find(j)
        if ri != rj:
            parent[max(ri, rj)] = min(ri, rj)
    return [find(i) for i in range(n)]


def merge(records, decisions=None):
    """Returns (clusters, review, merges). Clusters are lists of records.

    decisions maps a pair of record ids to 'same' or 'different': the owner's
    answers from the review file. They override the rules.
    """
    recs = [prepare(r) for r in records]
    decisions = decisions or {}

    review, edges, conflicts = [], [], []
    for i in range(len(recs)):
        for j in range(i + 1, len(recs)):
            verdict, reason = compare(recs[i], recs[j])
            told = decisions.get((recs[i]["id"], recs[j]["id"]))
            if told == "same":
                edges.append((i, j, "reviewed"))
            elif told == "different":
                conflicts.append((i, j))
            elif verdict == "merge":
                edges.append((i, j, reason))
            elif verdict == "review":
                review.append((i, j, reason))
                if "differ" in reason and "names differ" not in reason and "types differ" not in reason:
                    conflicts.append((i, j))

    # A title without its subtitle can match two works whose subtitles differ,
    # and would join them. Where that happens the bare title goes to review.
    root = components(len(recs), edges)
    clash = {root[i] for i, j in conflicts if root[i] == root[j]}
    kept = []
    for i, j, why in edges:
        if root[i] in clash and why != "reviewed" and bool(recs[i]["sub"]) != bool(recs[j]["sub"]):
            review.append((i, j, why + ", but the short title fits more than one work"))
        else:
            kept.append((i, j, why))
    root = components(len(recs), kept)
    still = [(recs[i]["id"], recs[j]["id"]) for i, j in conflicts if root[i] == root[j]]
    if still:
        raise SystemExit(f"merge joins records known to differ: {still}")

    groups = {}
    for i, r in enumerate(recs):
        groups.setdefault(root[i], []).append(r)
    # pairs already joined some other way need no review
    review = [(recs[i], recs[j], why) for i, j, why in sorted(review) if root[i] != root[j]]
    merges = [(recs[i], recs[j], why) for i, j, why in kept]
    return [groups[k] for k in sorted(groups)], review, merges
