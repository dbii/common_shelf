"""Read the vault's notes with plain Python, without Relate.

The tests compare what Relate answers with what these files say, so this
reader shares no code with the build or the queries. It understands only the
YAML that Relate writes in the frontmatter of a note: plain, single-quoted and
double-quoted scalars, literal blocks (| and |-), and lists whose items are
scalars or small maps (a link with properties).
"""
import os
import re

LINK = re.compile(r"^\[\[([A-Za-z]+)/([^\]]+)\]\]$")
ESCAPES = {"0": "\0", "a": "\a", "b": "\b", "t": "\t", "\t": "\t", "n": "\n", "v": "\v", "f": "\f",
           "r": "\r", "e": "\x1b", " ": " ", '"': '"', "/": "/", "\\": "\\", "N": "\x85",
           "_": "\xa0", "L": " ", "P": " "}


def double_quoted(s):
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if c != "\\":
            out.append(c)
            i += 1
            continue
        e = s[i + 1]
        width = {"x": 2, "u": 4, "U": 8}.get(e)
        if width:
            out.append(chr(int(s[i + 2:i + 2 + width], 16)))
            i += 2 + width
        else:
            out.append(ESCAPES[e])
            i += 2
    return "".join(out)


def scalar(v):
    v = v.strip()
    if v.startswith('"'):
        if not v.endswith('"') or len(v) < 2:
            raise ValueError(f"unclosed double-quoted scalar: {v!r}")
        return double_quoted(v[1:-1])
    if v.startswith("'"):
        return v[1:-1].replace("''", "'")
    if v in ("true", "false"):
        return v == "true"
    if v in ("", "null", "~"):
        return None
    if re.fullmatch(r"-?\d+", v):
        return int(v)
    if re.fullmatch(r"-?\d+\.\d+", v):
        return float(v)
    return v


def block(style, lines, i, indent):
    """a literal block scalar whose lines are indented by indent; returns (text, next i)"""
    pad = " " * indent
    out = []
    while i < len(lines) and (lines[i].startswith(pad) or lines[i] == ""):
        out.append(lines[i][indent:])
        i += 1
    while out and out[-1] == "" and style != "|+":
        out.pop()
    return "\n".join(out) + ("\n" if style == "|" else ""), i


def value(rest, lines, i, indent):
    """rest: what follows 'key:' or '- '; indent: where the parent key starts"""
    rest = rest.strip()
    if rest in ("|", "|-", "|+"):
        return block(rest, lines, i, indent + 2)
    return scalar(rest), i


def frontmatter(text):
    lines = text.split("\n")
    if lines[0] != "---":
        raise ValueError("no frontmatter")
    lines = lines[1:lines.index("---", 1)]
    data, i = {}, 0
    while i < len(lines):
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*):(.*)$", lines[i])
        if not m:
            raise ValueError(f"unexpected line: {lines[i]!r}")
        key, rest = m.group(1), m.group(2).strip()
        i += 1
        if rest != "":
            data[key], i = value(rest, lines, i, 0)
            continue
        items = []
        while i < len(lines) and lines[i].startswith("  - "):
            item = lines[i][4:]
            i += 1
            m2 = re.match(r"^([A-Za-z_]+):(?: (.*))?$", item)
            if m2 and not item.startswith(('"', "'")):
                entry = {}
                entry[m2.group(1)], i = value(m2.group(2) or "", lines, i, 4)
                while i < len(lines):
                    m3 = re.match(r"^    ([A-Za-z_]+):(?: (.*))?$", lines[i])
                    if not m3:
                        break
                    entry[m3.group(1)], i = value(m3.group(2) or "", lines, i + 1, 4)
                items.append(entry)
            else:
                v, i = value(item, lines, i, 2)
                items.append(v)
        data[key] = items
    return data


def target(item):
    """(label, name) of a link item, whether plain or with properties"""
    link = item["target"] if isinstance(item, dict) else item
    m = LINK.match(link)
    if not m:
        raise ValueError(f"not a link: {link!r}")
    return m.group(1), m.group(2)


def read(vault):
    """{label: {name: properties}}; links stay as lists under their type"""
    notes = {}
    for label in sorted(os.listdir(vault)):
        folder = os.path.join(vault, label)
        if label.startswith(".") or not os.path.isdir(folder):
            continue
        for fname in sorted(os.listdir(folder)):
            if not fname.endswith(".md") or fname == "index.md":
                continue
            with open(os.path.join(folder, fname), encoding="utf-8") as fh:
                data = frontmatter(fh.read())
            data["_file"] = fname[:-3]
            notes.setdefault(label, {})[data["name"]] = data
    return notes


class Shelf:
    """The facts the queries are about, taken from the notes."""

    def __init__(self, vault):
        self.notes = read(vault)
        self.sources = self.notes["Source"]
        self.works = self.notes["Work"]
        self.cites = {}          # source -> {work: 'CITES' | 'CITES_UNVERIFIED'}
        self.is_ = {}            # source -> work
        for s, d in self.sources.items():
            got = {}
            for kind in ("CITES_UNVERIFIED", "CITES"):          # CITES wins if both
                for item in d.get(kind, []):
                    got[target(item)[1]] = kind
            self.cites[s] = got
            (self.is_[s],) = [target(x)[1] for x in d["IS"]]
        self.cited_by = {}
        for s, got in self.cites.items():
            for w in got:
                self.cited_by.setdefault(w, set()).add(s)

    def complete(self, s):
        return self.sources[s]["complete"] is True
