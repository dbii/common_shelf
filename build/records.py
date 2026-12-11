"""Read data/*.json into one uniform list of citation records.

Only citation metadata leaves this module: author, title, year, type, place,
publisher, container. Raw source text and note text are never read.
Standard library only.
"""
import json
import re
import unicodedata

# file, source slug, author format, flavour
FILES = [
    ("chicaza-bibliography.json", "ethridge-2010", "inverted", "parser"),
    ("furstenberg-2008-works.json", "furstenberg-2008", "bibtex", "model"),
    ("scratch-of-a-pen-works.json", "calloway-2006", "natural", "parser"),
    ("a-spirited-resistance-works.json", "dowd-1992", "natural", "parser"),
    ("middle-ground-sample-works.json", "white-1991", "bibtex", "model"),
]

# White's sample groups its records under headings the extraction model made up (the book has
# no bibliography), so a primary tag from these is the model's judgement, not White's.
PRIMARY_SECTIONS = {"PUBLISHED PRIMARY SOURCES & COLLECTIONS", "ARCHIVAL COLLECTIONS"}
TYPES = {
    "incollection": "chapter", "inproceedings": "chapter",
    "phdthesis": "unpublished", "mastersthesis": "unpublished",
    "misc": "other", "unparsed": "other",
}
MONTH = (r"(?:January|February|March|April|May|June|July|August|September"
         r"|October|November|December)")


# ---------- text ----------

def ascii_fold(s):
    s = unicodedata.normalize("NFKD", s.replace("’", "'").replace("ß", "ss"))
    return s.encode("ascii", "ignore").decode()


def slugify(s):
    s = ascii_fold(s).lower().replace("'", "")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def clean(s):
    s = re.sub(r"``|''", '"', s or "")
    s = re.sub(r"[\x00-\x1f]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


# ---------- titles ----------

# The parsers sometimes ran past the end of one citation, so that the title
# holds page numbers, dates or prose from a note. Such a title is source text,
# not metadata: the record is quarantined and never reaches the vault.
NOTE_TEXT = [
    ("starts mid-sentence", re.compile(r"^[a-z](?![a-z]?'|[a-z]*-)")),
    ("publisher clause inside title", re.compile(r"\([A-Z][^()]*:[^()]*\d{4}\)|\([A-Z][^()]*\b1[89]\d\d\)")),
    ("unfinished publisher clause", re.compile(r"\([A-Z][^()]*: [A-Z][^()]*(, and|Press)")),
    ("page numbers inside title", re.compile(r"(?<!\d)\d{1,3}[-–]\d{1,3}[.;]\s|^\d{1,3}[):]|^\d{4}\)|\d{4}[-–]\d{4},\" ?\d")),
    ("note wording", re.compile(
        r"\b(ibid|quoted in|cited in|translated in|see also|see, for example"
        r"|thanks to|according to|more fully described)\b", re.I)),
    ("letter date", re.compile(rf"^(.{{0,40}}, )?{MONTH} [\dIl]")),
    ("two citations run together", re.compile(r"[,.]['\"]+ (in |[A-Z])")),
    ("several sentences", re.compile(r"[a-z]{3}\. [A-Z][a-z]+ [^.]*[a-z]{3}\. [A-Z]")),
]


def note_text_reason(title):
    for reason, rx in NOTE_TEXT:
        if rx.search(title):
            return reason
    return None


def repair_bibliography_title(author, title):
    """Ethridge only: entries where the author list or the series leaked into
    the title. Returns (author, title, changed)."""
    a0, t0 = author, title
    title = re.sub(r"^[-•—„. ]+", "", title)
    q = re.search(r"[\"“](.{15,}?)[.?]?[\"”](?=\s*(In |[A-Z]|Ph\.D|$))", title)
    if q and re.match(r"^[^\"]{0,250}[\"“]", title):
        title = q.group(1) + ("?" if "?" in q.group(0)[-3:] else "")
    else:
        # last co-author lost a surname: "Butler, Brian M., and Paul D." + "Welch, eds. Title"
        if re.search(r"\band (?:[A-Z][a-z]* )?[A-Z]\.$", author.strip()):
            m = re.match(r"^([A-Z][A-Za-z' ]{2,30}?)(, eds)?\. (.+)$", title)
            if m:
                author, title = author.strip() + " " + m.group(1), m.group(3)
        # the same with a first author reduced to an initial: "Lewis, R." + "B., and X Y. Title"
        elif re.search(r", [A-Z]\.$", author.strip()):
            m = re.match(r"^((?:[A-Z]\., and [A-Za-z ]{3,30})|(?:[A-Z][a-z]+(?=, ed)))(, eds?)?\. (.{10,})$", title)
            if m:
                author, title = author.strip() + " " + m.group(1), m.group(3)
        # series or imprint after the title
        m = re.match(r"^(.{12,}?[a-z\d)]{2,})\. (?=[A-Z]).*(\bno\b|\bvol\b|Series|Report|Papers?|Bulletin"
                     r"|Collections|Monograph|University|Press|Survey|\d)", title)
        if m:
            title = m.group(1)
    title = re.sub(r"[.,] (znd|2nd|rev\.?) ed\.?$", "", title)
    return author, title.strip(" .,"), (author, title) != (a0, t0)


# ---------- names ----------

SUFFIX = re.compile(r"^(jr|sr|ii|iii|iv)\.?$", re.I)
PARTICLES = {"de", "du", "la", "le", "van", "von", "der", "den", "des", "d'", "st."}
BAD_NAME = re.compile(r"[;:\"\d()]|\bMSS?\b|\b(Press|Books|Reprint|Archiv|Papers|Collections"
                      r"|Gazette|War|Revolution|Memoir|Letters|Documents|Ohio|Country|Indians"
                      r"|Mississippi|Treaties)\b")


def person(given, surname, suffix=""):
    given, surname = clean(given).strip(" ,"), clean(surname).strip(" ,.")
    if surname.startswith("Archives"):      # an institution, not a person
        given, surname = "", f"{surname} ({given})" if given else surname
    display = " ".join(x for x in (given, surname, suffix) if x)
    key = slugify(surname).split("-")[-1] if slugify(surname) else ""
    name = slugify(" ".join(x for x in (surname, given, suffix) if x))
    return {"display": display, "key": key, "name": name, "surname": surname}


def parse_natural(s):
    """'Robert F. Berkhofer, Jr.' -> person"""
    s = re.sub(r"^(and )?(eds?|trans)\.? (and eds?\.? )?", "", clean(s).strip(" ,"))
    words = s.split()
    # one bare word, or a phrase with "of", is a stray piece of a title
    if len(words) < 2 or "of" in words:
        return None
    suffix = ""
    if len(words) > 1 and SUFFIX.match(words[-1].strip(",")):
        suffix = words.pop().strip(",")
        words[-1] = words[-1].strip(",")
    if not words:
        return None
    i = len(words) - 1
    while i > 1 and words[i - 1].lower() in PARTICLES:
        i -= 1
    return person(" ".join(words[:i]), " ".join(words[i:]), suffix)


def parse_inverted(s):
    parts = [p.strip() for p in s.split(",") if p.strip()]
    if not parts:
        return None
    suffix = ""
    for p in list(parts[1:]):
        if SUFFIX.match(p):
            suffix = p
            parts.remove(p)
    if len(parts) == 1:
        return person("", parts[0], suffix)
    return person(" ".join(parts[1:]), parts[0], suffix)


def strip_roles(s):
    s = re.sub(r",?\s*\b(eds?|trans|comps?)\b\.?(,? and (eds?|trans)\b\.?)?\s*,?\s*(and)?\s*$", "", s.strip())
    s = re.sub(r",\s*(trans|eds?)\.?,\s*and\s*$", "", s)
    return s.strip(" ,")


def split_list(s):
    """'A, B, Jr., and C' -> ['A', 'B, Jr.', 'C']"""
    parts = [p.strip() for p in re.split(r",\s*and\s+|\s+and\s+|\s*&\s*|,\s*", s) if p.strip()]
    out = []
    for p in parts:
        if SUFFIX.match(p) and out:
            out[-1] += ", " + p
        else:
            out.append(p)
    return out


def people(s, fmt):
    s = clean(s)
    if not s:
        return []
    if fmt == "bibtex":
        got = [parse_inverted(p) for p in re.split(r"\s+and\s+", s) if p.strip() != "others"]
    else:
        s = strip_roles(re.sub(r"(?<=[^\W\d_]{2})\.$", "", s))
        if fmt == "inverted":
            s = re.sub(r",(?=\S)", ", ", s)
            m = re.match(r"^([^,]+),\s*([^,]+)((?:,\s*(?:Jr|Sr|III|II)\.?)?)(?:,\s*(.*))?$", s)
            if not m:
                got = [parse_inverted(s)]
            else:
                got = [parse_inverted(m.group(1) + ", " + m.group(2) + m.group(3))]
                rest = re.sub(r"^and\s+", "", m.group(4) or "")
                # "Surname, Given and Other Person" without a comma
                if " and " in m.group(2):
                    g, r = m.group(2).split(" and ", 1)
                    got = [parse_inverted(m.group(1) + ", " + g)]
                    rest = r + (", " + rest if rest else "")
                got += [parse_natural(p) for p in split_list(rest)]
        else:
            got = [parse_natural(p) for p in split_list(s)]
    return [p for p in got if p and len(p["key"]) > 1 and p["key"] != "and" and p["name"] and len(p["display"]) <= 60]


# ---------- records ----------

def year_of(v):
    m = re.search(r"\b(1[4-9]\d\d|20[0-2]\d)\b", str(v or ""))
    return int(m.group(1)) if m else None


def short(s, limit=80):
    """A place or publisher, or nothing when reprint notes are mixed in."""
    s = clean(s).strip(" ,.")
    return s if s and len(s) <= limit and not re.search(r"[;\d]|[Rr]eprint", s) else None


def container_of(s):
    s = re.sub(r"[.,]? (and ed|rev\. edn)\.?$", "", clean(s)).strip(" ,.")
    if (not s or len(s) > 120 or re.search(r"\bibid\b|http|[Ee]dited|[Tt]ranslated|,\"|\bed\. |" + MONTH + r" \d", s)):
        return None
    return s


def load(data_dir):
    """Returns (records, quarantined, report)."""
    records, quarantined, report = [], [], {}
    for fname, source, fmt, flavour in FILES:
        with open(f"{data_dir}/{fname}", encoding="utf-8") as fh:
            doc = json.load(fh)
        rep = report[source] = {"read": len(doc["records"]), "loaded": 0, "quarantined": 0,
                                "repaired": 0, "not_loaded_lists": len(doc.get("unparsed", doc.get("archival", [])))}
        for i, r in enumerate(doc["records"]):
            rid = f"{source}#{i:04d}"
            title = clean(r.get("title")).strip(" ,")
            author_text = clean(r.get("author"))
            flags = list(r.get("flags") or [])

            if source == "ethridge-2010" and title:
                author_text, title, changed = repair_bibliography_title(author_text, title)
                rep["repaired"] += changed

            reason = "no title" if len(title) < 3 else None
            # the model files give clean titles; the bibliography has no prose
            if not reason and fmt == "natural":
                reason = note_text_reason(title)
            if not reason and flavour == "parser" and len(title) > 200:
                reason = "title over 200 characters"
            if not reason and "looks-like-document" in flags:
                if re.match(r"^\d{4}\s*[-–]", title) or (re.match(r"^\d{4}$", title) and r.get("cited_via")):
                    reason = "title lost, only its dates remain"
            if not reason and re.match(r"^\d+ vols?$", title):
                reason = "no title"
            if not reason and fmt == "natural" and re.match(r"^\d{4}\s*[-–]\s*\d{4}$", title):
                reason = "title lost, only its dates remain"
            if reason:
                quarantined.append((rid, reason, title))
                rep["quarantined"] += 1
                continue

            # a person field that is plainly not a person
            if fmt == "natural" and BAD_NAME.search(author_text) and "author-suspect" not in flags:
                flags.append("author-suspect")
            suspect = "author-suspect" in flags

            authors, editors = [], []
            if not suspect:
                named = people(author_text, fmt)
                if r.get("role") or re.search(r"\beds?\b\.?,?$", author_text):
                    editors = named
                else:
                    authors = named
            # Ethridge's container_editors is unreliable and is not read at all
            ed_text = clean(r.get("editors") or (r.get("editor") if r["type"] == "book" else ""))
            ed_text = re.split(r"(?<=[a-z]{3})\. (?=[A-Z][a-z]{3,})|, with |, \d+ vols", ed_text)[0]
            if ed_text and not BAD_NAME.search(ed_text) and "]" not in ed_text:
                editors += people(ed_text, "bibtex" if flavour == "model" else "natural")
            names = {p["name"] for p in authors}
            editors = [p for p in editors if p["name"] not in names]

            records.append({
                "id": rid, "source": source,
                "type": TYPES.get(r["type"], r["type"]),
                "title": title,
                "year": year_of(r.get("year")),
                "orig_year": year_of(r.get("orig_year")),
                "authors": authors, "editors": editors,
                "place": short(r.get("place") or r.get("address")),
                "publisher": short(r.get("publisher")),
                "container": (container_of(r.get("container") or r.get("journal") or r.get("booktitle"))
                              if TYPES.get(r["type"], r["type"]) in ("article", "chapter") else None),
                "primary": r.get("section") in PRIMARY_SECTIONS,
                "flags": flags,
                "verified": bool(r.get("verified")) if flavour == "model" else True,
            })
            rep["loaded"] += 1
    return records, quarantined, report
