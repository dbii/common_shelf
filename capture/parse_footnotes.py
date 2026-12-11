#!/usr/bin/env python3
"""Extract cited works from the footnotes of a journal article (Chicago notes style).

Usage: parse_footnotes.py <ocr.tsv> <out.json>
Input TSV columns: file, line#, x, y, width, text (from capture/ocr.swift on page images).
Steps: find the footnote zone on each page by its tighter line spacing, split it into
numbered notes, then pull out full citations (books, chapters, articles). Shortened
repeat citations are not turned into records; they are counted as mentions.
"""
import csv, json, re, sys, collections

YEAR = r'(?:1[5-9]|20)\d\d'
STAMP = re.compile(r'AMERICAN HISTORICAL REVIEW|^JUNE 2008$|content downloaded|All use subject|^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3} ')
LEAD = {'see', 'also', 'on', 'for', 'in', 'and', 'cf', 'the', 'by', 'but', 'from', 'quoted', 'as', 'of', 'to', 'with', 'include', 'includes', 'is', 'are', 'e.g', 'esp'}

def pages(path):
    pg = collections.OrderedDict()
    for r in csv.reader(open(path, encoding='utf-8'), delimiter='\t', quoting=csv.QUOTE_NONE):
        pg.setdefault(r[0], []).append((float(r[2]), float(r[3]), r[5].strip()))
    return pg

def note_lines(lines):
    """Footnote lines of one page, in reading order."""
    body = [l for l in lines if 0.07 < l[1] < 0.84 and not STAMP.search(l[2])]
    body.sort(key=lambda l: (round(l[1] / 0.007), l[0]))
    if len(body) < 3: return []
    # footnotes are set tighter than body text: find the earliest line from which
    # nearly all remaining lines sit close to a neighbour
    ys = [l[1] for l in body]
    tight = [(i > 0 and ys[i] - ys[i - 1] < 0.0138) or (i + 1 < len(ys) and ys[i + 1] - ys[i] < 0.0138) for i in range(len(ys))]
    start = None
    for i in range(len(body)):
        rest = tight[i:]
        if tight[i] and len(rest) >= 2 and sum(rest) / len(rest) >= 0.9:
            start = i; break
    if start is None: return []
    return body[start:]

def join(lines):
    out = ''
    for t in lines:
        t = t.replace('“', '"').replace('”', '"').replace('’', "'").replace('‘', "'")
        if re.search(r'[A-Za-zé]-$', out) and t[:1].islower(): out = out[:-1] + t
        elif re.search(r'\d-$', out) and t[:1].isdigit(): out = out + t
        else: out = (out + ' ' + t).strip()
    return re.sub(r'\s+', ' ', out)

def page_body(lines):
    body = [l for l in lines if 0.07 < l[1] < 0.84 and not STAMP.search(l[2])]
    body.sort(key=lambda l: (round(l[1] / 0.007), l[0]))
    return body

def notes(pg):
    """Yield (number, text, inferred). A note starts on an indented line; the number is
    read from the line, or inferred from the sequence when OCR dropped it."""
    cur_n, cur, cur_inf, expect = None, [], False, 1
    for f, lines in pg.items():
        zone = note_lines(lines)
        if not zone:
            # fallback for pages with a very short footnote block: start at the expected number
            body = page_body(lines)
            for i, (x, y, t) in enumerate(body):
                m = re.match(r'(\d{1,3}) (?=[A-Z"\'])', t)
                if m and y > 0.3 and 0 <= int(m.group(1)) - expect <= 3: zone = body[i:]; break
        if not zone: continue
        left = min(x for x, _, _ in zone)
        if len(zone) < 3: left -= 0.028          # a lone note line is itself the indented start
        for x, y, t in zone:
            indent = x - left
            m = re.match(r'(\d{1,3}) (?=\S)', t)
            numbered = m and indent > 0.012 and 0 <= int(m.group(1)) - expect <= 6
            unnumbered = (not numbered) and 0.015 < indent < 0.045 and cur_n is not None and not m
            if numbered or unnumbered:
                if cur_n is not None: yield cur_n, join(cur), cur_inf
                if numbered: cur_n, cur, cur_inf = int(m.group(1)), [t[m.end():]], False
                else: cur_n, cur, cur_inf = expect, [t.lstrip(', ')], True
                expect = cur_n + 1
            elif cur_n is not None:
                cur.append(t)
    if cur_n is not None: yield cur_n, join(cur), cur_inf

def clean_author(pre):
    """Trailing run of name tokens before the title; drops lead-in prose."""
    toks = pre.strip(' ,').split(' ')
    out = []
    for tok in reversed(toks):
        w = tok.strip(',;:()"')
        if re.match(r"^([A-ZÀ-Ý][\w'.\-é]*|de|la|le|du|van|von|d'[A-Z]\w+|and|Jr\.?|eds?\.?|trans\.?)$", w) and w.lower().rstrip('.') not in LEAD - {'and'}:
            out.append(tok)
        else: break
    a = ' '.join(reversed(out)).strip(' ,')
    return re.sub(r'^(and|eds?\.?,?)\s+', '', a)

def norm(t):
    return re.sub(r'[^a-z0-9]+', ' ', re.split(r'[:;]', t)[0].lower()).strip()

def surname(a):
    a = re.sub(r',? (eds?|trans)\.?$', '', a).split(' and ')[0].split(',')[0].strip()
    return re.sub(r'[^a-z]', '', a.split(' ')[-1].lower()) if a else ''

BOOK = re.compile(r'\((?:(?:[A-ZÀ-Ý][\w.\'\- é]+(?:, [A-Z][\w.]+\.?)?(?: and [A-Z][\w ]+)?), )?(?:(' + YEAR + r')[-–])?(' + YEAR + r')\)')
ART = re.compile(r'"([^"]{6,300}?),?" ([A-Z][^()";]{2,80}?),? (?:(?:\d+(?:st|nd|rd|th)|n\.s\.) ser\.,? )?(\d{1,3})(?:, no\. \d+)? \(([^()]{0,24}?(' + YEAR + r'))\): ?(\d+)')

def citations(text):
    out, used = [], []
    for m in ART.finditer(text):
        pre = text[max(0, m.start() - 90):m.start()]
        out.append({'type': 'article', 'author': clean_author(pre), 'title': m.group(1).strip(), 'container': m.group(2).strip(' ,'), 'year': int(m.group(5)), 'span': (m.start(), m.end())})
        used.append((m.start(), m.end()))
    for m in BOOK.finditer(text):
        if any(s <= m.start() < e for s, e in used): continue
        seg_start = max([i + len(d) for d in ('; ', '. See ', '. For ', '. On ', ') and ') for i in [text.rfind(d, 0, m.start())] if i >= 0] + [0])
        seg = text[seg_start:m.start()].strip()
        if len(seg) < 8 or seg.count('"') == 1 and '," in ' not in seg and not seg.endswith('"'): seg = text[max(0, m.start() - 260):m.start()].strip()
        rec = {'year': int(m.group(2)), 'span': (seg_start, m.end())}
        ch = re.search(r'"([^"]{6,300}?),?" in (.+)$', seg)
        if ch:
            rec['type'] = 'chapter'; rec['title'] = ch.group(1).strip()
            rec['author'] = clean_author(seg[:ch.start()])
            cont = ch.group(2)
            em = re.match(r'(.+?),? eds?\.,? (.+)$', cont)
            if em: rec['container_editors'], rec['container'] = em.group(1).strip(), em.group(2).strip(' ,')
            else:
                parts = cont.split(', ', 1); rec['container'] = (parts[1] if len(parts) > 1 else cont).strip(' ,')
        else:
            em = re.match(r'(.*?),? (eds?|trans)\.,? (.+)$', seg)
            sp = None
            if em and len(em.group(1)) < 120: a, title, role = clean_author(em.group(1)), em.group(3), em.group(2)
            else:
                role = None
                # author ends at the first comma that is followed by a title-like capital
                sp = re.search(r"((?:[A-ZÀ-Ý][\w'.\-é]*|de|la|le|du|van|von|and|Jr\.?|,)(?: |$))+?, (?=[A-Z\"'])", seg)
                best = None
                for cm in re.finditer(r', (?=[A-ZÀ-Ý"\'\d])', seg):
                    cand = clean_author(seg[:cm.start()])
                    if cand and len(cand.split()) >= 2 and seg[:cm.start()].endswith(cand): best = (cand, seg[cm.end():]); break
                if not best: continue
                a, title = best
            rec.update({'type': 'book', 'author': a, 'title': re.sub(r',? (\d+(?:st|nd|rd|th)|rev\.) ed\.?$|,? \d+ vols\.?$|,? trans\. .+$', '', title.strip(' ,')).strip(' ,')})
            if role: rec['role'] = role
        if rec.get('title') and len(rec['title']) > 3 and rec.get('author'):
            out.append(rec)
    return out

def main(src, dst):
    pg = pages(src)
    allnotes = list(notes(pg))
    works, order = {}, []
    for n, text, _ in allnotes:
        for c in citations(text):
            key = surname(c['author']) + '|' + norm(c['title'])
            c.pop('span', None)
            if key not in works:
                c['key'] = key; c['notes'] = [n]; c['flags'] = []
                if re.search(r'\d[sSoOlI]\d', c['title']): c['flags'].append('ocr-digit-suspect')
                if len(c['author']) > 70 or len(c['author'].split()) < 2: c['flags'].append('author-suspect')
                if len(c['title']) > 220: c['flags'].append('title-suspect')
                works[key] = c; order.append(key)
            elif n not in works[key]['notes']: works[key]['notes'].append(n)
    # count shortened repeat citations: "Surname, First Words of Title, page"
    alltext = ' '.join(t for _, t, _ in allnotes)
    for k in order:
        w = works[k]; sn = w['author'].split(' and ')[0].split(',')[0].split(' ')[-1]
        short = ' '.join(re.split(r'[:,]', w['title'])[0].split(' ')[:2])
        w['mentions'] = len(re.findall(re.escape(sn) + r', (?:"|\')?' + re.escape(short), alltext))
    recs = [works[k] for k in order]
    json.dump({'notes': [{'n': n, 'text': t, 'number_inferred': inf} for n, t, inf in allnotes], 'records': recs}, open(dst, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    nums = [n for n, _, _ in allnotes]
    missing = sorted(set(range(1, max(nums) + 1)) - set(nums)) if nums else []
    print('numbers inferred for notes', [n for n, _, inf in allnotes if inf])
    print('notes found', len(allnotes), '| highest number', max(nums) if nums else 0, '| missing', missing)
    print('distinct works', len(recs), dict(collections.Counter(r['type'] for r in recs)))
    print('flagged', sum(bool(r['flags']) for r in recs), dict(collections.Counter(f for r in recs for f in r['flags'])))

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
