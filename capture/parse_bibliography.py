#!/usr/bin/env python3
"""Turn OCR lines of a Chicago-style bibliography into structured records.

Usage: parse_bibliography.py <ocr.tsv> <out.json>
Input TSV columns: file, line#, x, y, width, text (from capture/ocr.swift).
Entry boundaries come from the hanging indent: a line at the page's left
margin starts an entry; a leading dash repeats the previous author.
Every record keeps its raw text and a list of review flags.
"""
import csv, json, re, sys, collections

DASH = re.compile(r'^\s*[-—–_]{1,3}\s*([.,])\s*')
FOOT = re.compile(r'^(\d{3}\s+)?BIBLIOGRAPHY(\s+\d{3})?$|^\d{3,4}$')   # a stray mark can add a 4th digit
PUB = re.compile(r'(?:^|\. |\.\" )([A-Z][A-Za-z\' \-]{2,28}(?:, (?:[A-Z][A-Za-z]*\.? ?){1,3})?): ([^:]{3,90}?), ((?:1[5-9]|20)\d\d(?:[-–]\d{2,4})?)\.?\s*$')
YEAR = re.compile(r'\b((?:1[5-9]|20)\d\d)\b')

def load(path):
    pages = collections.OrderedDict()
    for r in csv.reader(open(path, encoding='utf-8'), delimiter='\t', quoting=csv.QUOTE_NONE):
        pages.setdefault(r[0], []).append((float(r[2]), float(r[3]), r[5].strip()))
    return pages

def page_no(lines):
    for _, y, t in lines:
        m = re.search(r'(?<!\d)(\d{3})', t) if FOOT.match(t) and y > 0.9 else None
        if m: return int(m.group(1))
    return None

def entries(pages):
    """Yield (section, page, [lines]) in page order; joins entries across pages."""
    numbered = []
    for f, lines in pages.items():
        numbered.append((page_no(lines), f, lines))
    # pages with no footer number keep capture order between their neighbours
    last = 0; ordered = []
    for n, f, lines in numbered:
        last = n if n else last + 0.5
        ordered.append((last, f, lines))
    ordered.sort(key=lambda x: x[0])
    # a page captured twice: keep the scan with the later filename (the re-capture)
    latest = {}
    for n, f, lines in ordered:
        if n not in latest or f > latest[n][1]: latest[n] = (n, f, lines)
    ordered = sorted(latest.values(), key=lambda x: x[0])
    section = 'published'; cur = None
    for n, f, lines in ordered:
        body = [(x, y, t) for x, y, t in sorted(lines, key=lambda l: l[1])
                if t and not (FOOT.match(t) and y > 0.9) and not t.startswith('From Chicaza to Chickasaw: The Eur') and t != 'Bibliography']
        if not body: continue
        # continuation lines are the most common indent on a page; entries start to
        # the left of it, repeated-author (dash) entries start to the right of it
        hist = collections.Counter(round(x, 2) for x, _, _ in body)
        mode = hist.most_common(1)[0][0]
        near = [x for x, _, _ in body if abs(x - mode) < 0.008]
        cont = sum(near) / len(near)
        for x, y, t in body:
            if t in ('ARCHIVAL SOURCES', 'PUBLISHED WORKS'):
                if cur: yield cur
                cur = None; section = 'archival' if t.startswith('ARCH') else 'published'; continue
            is_dash = bool(DASH.match(t)) or (x - cont) > 0.012
            is_start = is_dash or (cont - x) > 0.012
            if section == 'archival': is_start, is_dash = True, False
            if is_start:
                if cur: yield cur
                cur = {'section': section, 'page': n, 'lines': [t], 'orphan': False, 'dash': is_dash}
            elif cur is None:
                cur = {'section': section, 'page': n, 'lines': [t], 'orphan': True, 'dash': False}
            else:
                cur['lines'].append(t)
    if cur: yield cur

def join(lines):
    out = ''
    for l in lines:
        if out.endswith('-') and re.search(r'[a-z]-$', out) and l[:1].islower():
            out = out[:-1] + l            # soft hyphen at line break
        else:
            out = (out + ' ' + l).strip()
    out = out.replace('“', '"').replace('”', '"').replace('’', "'").replace('‘', "'")
    return re.sub(r'\s+', ' ', out)

def split_author(text):
    """Return (author, rest) for an unquoted (book-like) entry."""
    i = 0
    while True:
        m = re.search(r'\. (?=[A-Z0-9"\'])', text[i:])
        if not m: return text, ''
        end = i + m.start()
        head, rest = text[:end], text[end + 2:]
        last = re.split(r'[ ,]', head)[-1]
        nxt = re.match(r'([A-Z][\w\'-]+)\. ', rest)        # "E. Holland. Title"
        if len(last) == 1 and last.isupper() and (rest.startswith('and ') or re.match(r"[A-Z][\w'-]+, and ", rest) or nxt and ',' in head and len(nxt.group(1)) < 14 and not re.match(r'(Vol|The|A|An)$', nxt.group(1))):
            i = end + 2; continue
        if len(last) == 1 and last.isupper() and ',' not in head:
            i = end + 2; continue
        return head + '.', rest

def norm_title(t):
    t = re.split(r'[:;]', t)[0].lower()
    return re.sub(r'[^a-z0-9]+', ' ', t).strip()

def surname(a):
    a = re.sub(r'\b(eds?|trans|comps?)\b\.?', '', a)
    return re.sub(r'[^a-z]', '', a.split(',')[0].lower())

def parse(raw, prev_author, dash=False):
    rec = {'raw': raw, 'flags': []}
    m = DASH.match(raw) or (re.match(r'\s*([.,])?\s*', raw) if dash else None)
    if m:
        body = raw[m.end():]
        rec['repeated_author'] = True
        rec['author'] = prev_author or ''
        if not prev_author: rec['flags'].append('dash-without-previous-author')
        if m.group(1) == ',' or re.match(r'(eds?|trans)\.', body):                         # "———, ed." style
            m2 = re.match(r'((?:eds?|trans|comps?)\.?,?\s*(?:and\s+(?:eds?|trans)\.?)?)\s*', body)
            if m2: rec['role'] = m2.group(1).strip(' .,'); body = body[m2.end():]
        quoted = body.startswith('"')
    else:
        q = raw.find('"')
        first_stop = re.search(r'\. (?=[A-Z0-9"])', raw)
        quoted = q != -1 and first_stop is not None and q <= first_stop.end() + 60 and raw[:q].rstrip().endswith('.')
        if quoted:
            rec['author'] = raw[:q].strip(); body = raw[q:]
        else:
            rec['author'], body = split_author(raw)
    ym = YEAR.findall(raw); rec['year'] = int(ym[-1]) if ym else None
    if not ym: rec['flags'].append('no-year')
    pub = PUB.search(body)
    if pub: rec['place'], rec['publisher'] = pub.group(1).strip(), pub.group(2).strip()
    if quoted:
        qm = re.match(r'"(.+?)[.,?!]?"\s*(.*)$', body)
        if not qm:
            rec['type'] = 'unparsed'; rec['flags'].append('unclosed-quote'); rec['title'] = body; return rec
        rec['title'], tail = qm.group(1).strip(), qm.group(2)
        if tail.startswith('In '):
            rec['type'] = 'chapter'
            c = tail[3:]
            cm = re.match(r'(.+?)(?:, (?:\d+(?:st|nd|rd|th) ed\.|rev\. ed\.|vol\. \d+))*, (?:edited|translated|compiled|ed\.) ', c) or re.match(r'(.+?), \d+[-–]\d+\.', c) or re.match(r'(.+?)\. [A-Z]', c)
            if cm: rec['container'] = cm.group(1).strip()
            else: rec['flags'].append('no-container')
            em = re.search(r'edited (?:and translated )?by (.+?)(?:, \d+[-–]\d+| and translated by|\. [A-Z])', c)
            if em: rec['container_editors'] = em.group(1).strip()
        elif re.search(r'\((?:[A-Za-z]+\.? )?(?:1[5-9]|20)\d\d\): ?\d', tail) or re.search(r'\d+, no\. \d+', tail):
            rec['type'] = 'article'
            jm = re.match(r'(.+?) (?:\d+|n\.s\.|[IVXL]+)[ ,(]', tail)
            if jm: rec['container'] = jm.group(1).strip(' ,.')
            else: rec['flags'].append('no-journal')
        elif re.search(r'[Pp]aper presented|diss\.|[Tt]hesis|[Mm]anuscript|[Rr]eport', tail):
            rec['type'] = 'unpublished'
        else:
            rec['type'] = 'other'; rec['flags'].append('quoted-unclassified')
    else:
        rec['type'] = 'book'
        t = body[:pub.start()] if pub else body
        rec['title'] = re.sub(r'\s+', ' ', t).strip(' .')
        if not pub: rec['flags'].append('no-publisher-clause')
        em = re.search(r'\. (Edited|Translated|Compiled)(?: and (?:translated|edited))? by (.+)$', rec['title'])
        if em: rec['editors'] = em.group(2).strip(' .'); rec['title'] = rec['title'][:em.start()].strip(' .')
        om = re.search(r'\. ((?:1[5-9]|20)\d\d)$', rec['title'])        # "Title. 1929. Reprint, ..."
        if om: rec['orig_year'] = int(om.group(1)); rec['title'] = rec['title'][:om.start()]
        rec['title'] = re.sub(r'\. (Reprint|\d+(?:st|nd|rd|th) ed|Rev\. ed|\d+ vols|Vols?\. [\d-]+).*$', '', rec['title']).strip(' .')
        if len(rec['title']) < 4: rec['flags'].append('short-title')
    if not rec.get('author') or len(rec['author']) > 140: rec['flags'].append('author-suspect')
    if re.search(r'\d[sSoOlI]\d|\b[sSoOlI]\d{3}\b|\b\d{2}[sSoOlI]\d\b', raw): rec['flags'].append('ocr-digit-suspect')
    return rec

def main(src, dst):
    recs, archival, prev = [], [], None
    for e in entries(load(src)):
        raw = join(e['lines'])
        if e['section'] == 'archival':
            archival.append(raw); continue
        if e['orphan'] and recs:                      # continuation of an entry cut by the capture
            raw = '[…] ' + raw
        r = parse(raw.replace('[…] ', ''), prev, e['dash'])
        r['page'] = e['page']
        if e['orphan']: r['flags'].append('starts-mid-entry')
        if r.get('author') and not r.get('repeated_author') and not e['orphan']: prev = r['author']
        r['key'] = (surname(r.get('author', '')) + '|' + norm_title(r.get('title', '')))[:120]
        if r['type'] in ('chapter',) and r.get('container'): r['container_key'] = norm_title(r['container'])
        recs.append(r)
    json.dump({'records': recs, 'archival': archival}, open(dst, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    c = collections.Counter(r['type'] for r in recs)
    fl = collections.Counter(f for r in recs for f in r['flags'])
    print('records', len(recs), dict(c)); print('archival lines', len(archival))
    print('flagged records', sum(bool(r['flags']) for r in recs), dict(fl))

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
