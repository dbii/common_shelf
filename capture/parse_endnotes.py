#!/usr/bin/env python3
"""Extract cited works from segmented endnotes in "Author, Title (City: Publisher, Year)" style.

Usage: parse_endnotes.py <notes.json from segment_notes.py> <out.json> [--place-year]
Default style is "(City: Publisher, Year)"; --place-year handles "(City, Year)".
Reports a recall estimate: publication parentheticals and journal citations found in the
text versus the number turned into records.
"""
import json, re, sys, collections
sys.path.insert(0, __import__('os').path.dirname(__file__))
from parse_footnotes import clean_author, norm, surname

Y = r'(?:1[5-9]|20)\d\d'
PUBP = re.compile(r'\(((?:[^()]|\([^()]*\))*?): ((?:[^()]|\([^()]*\))*?), (?:(' + Y + r')[-–]\d{2,4}|(' + Y + r'))\)')
ART = re.compile(r'"([^"]{6,300}?),?" ([A-Z][^()";]{2,90}?),? (?:(?:\d+(?:st|nd|rd|th)|3d|n\.s\.) ser\.,? )?(\d{1,3})(?:, no\. \d+)? \(([^()]{0,24}?(' + Y + r'))\)[,:] ?(\d+)')
PLYR = re.compile(r'\((?:(' + Y + r'); )?([A-ZÀ-Ý][\w.\'\- é]+(?:, [A-Z][\w.]+\.?)?(?: and [A-Z][\w ]+)?), (?:' + Y + r'[-–])?(' + Y + r')\)')
ART2 = re.compile(r'"([^"]{6,300}?),?" ([A-Z][^()";]{2,90}?),? (?:(?:\d+(?:st|nd|rd|th)|3d|n\.s\.) ser\.,? )?(\d{1,3})(?:, no\. \d+)? \(([^()]{0,24}?(' + Y + r'))\): ?(\d+)')
STYLE = 'publisher'
TRIM = re.compile(r',? (\d+ vols\.?|\d+(?:st|nd|rd|th|d) ed\.?|rev\. ed\.?|reprint.*|trans\. .+|vol\. \d+.*)$', re.I)

def split_author_title(seg):
    em = re.match(r'(.*?),? (eds?|trans|comps?)\.,? (.+)$', seg)
    if em and len(clean_author(em.group(1))) > 3:
        return clean_author(em.group(1)), em.group(3), em.group(2)
    for cm in re.finditer(r', (?=[A-ZÀ-Ý"\'\d])', seg):
        cand = clean_author(seg[:cm.start()])
        if cand and len(cand.split()) >= 2 and seg[:cm.start()].endswith(cand):
            return cand, seg[cm.end():], None
    return None

def citations(text):
    out, used = [], []
    art, pub = (ART, PUBP) if STYLE == 'publisher' else (ART2, PLYR)
    for m in art.finditer(text):
        out.append({'type': 'article', 'author': clean_author(text[max(0, m.start() - 90):m.start()]), 'title': m.group(1).strip(),
                    'container': m.group(2).strip(' ,'), 'year': int(m.group(5))})
        used.append((m.start(), m.end()))
    for m in pub.finditer(text):
        if any(s <= m.start() < e for s, e in used): continue
        start = max([i + len(d) for d in ('; ', '. See ', '. For ', '. On ', '. Cf. ', ') and ', '), and ') for i in [text.rfind(d, 0, m.start())] if i >= 0] + [0])
        seg = text[start:m.start()].strip()
        seg = re.sub(r'^(?:see also|see|cf\.|and|also|quoted in|cited in|reprinted in|e\.g\.,?)\s+', '', seg, flags=re.I)
        if STYLE == 'publisher': rec = {'year': int(m.group(3) or m.group(4)), 'place': m.group(1).strip(), 'publisher': m.group(2).strip()}
        else:
            rec = {'year': int(m.group(3)), 'place': m.group(2).strip()}
            if m.group(1): rec['orig_year'] = int(m.group(1))
        ch = re.search(r'"([^"]{4,300}?),?" in (.+)$', seg)
        if ch:
            rec.update({'type': 'chapter', 'title': ch.group(1).strip(), 'author': clean_author(seg[:ch.start()])})
            te = re.match(r'(.+?), (?:ed\.|eds\.|edited by|comp\.|trans\.) (.+)$', ch.group(2))
            st = None if te else split_author_title(ch.group(2))
            if te: rec['container'], rec['container_editors'] = TRIM.sub('', te.group(1).strip(' ,.')).strip(' ,.'), te.group(2).strip(' ,.')
            elif st: rec['container_editors'], rec['container'] = st[0], TRIM.sub('', st[1].strip(' ,.')).strip(' ,.')
            else: rec['container'] = TRIM.sub('', ch.group(2).strip(' ,.'))
        else:
            # a letter or document printed in a collection: keep the collection as the work
            li = seg.rfind(', in ')
            if li != -1 and '"' not in seg[li:]:
                seg = seg[li + 5:]; rec['cited_via'] = 'document in collection'
            editors = None
            te = re.match(r'^(.+), (?:ed\.|eds\.|comp\.|trans\.|edited by) ([A-ZÀ-Ý][^,;]*(?:,? (?:and [A-Z][^,;]*|Jr\.))*)$', seg)
            if te: seg, editors = te.group(1), te.group(2).strip(' ,.')      # "Title, ed. Name"
            st = split_author_title(seg)
            if not st and (editors or rec.get('cited_via')) and len(seg) > 8 and seg[0].isupper():
                st = ('', seg, None)                                          # edited work with no personal author
            if not st:
                out.append({'type': 'unparsed', 'raw': seg[-200:], **rec}); continue
            author, title = st[0], st[1].strip(' ,.')
            jm = re.match(r'(Jr\.|Sr\.|III|II),? (.+)$', title)
            if jm: author, title = author + ', ' + jm.group(1), jm.group(2)
            te2 = re.match(r'(.+?), (?:ed\.|eds\.|edited by|comp\.|trans\.) (.+)$', title)
            if te2: title, editors = te2.group(1), te2.group(2).strip(' ,.')
            rec.update({'type': 'book', 'author': author, 'title': TRIM.sub('', title).strip(' ,.')})
            if editors: rec['editors'] = editors
            if st[2]: rec['role'] = st[2]
        out.append(rec)
    return out

def main(src, dst):
    d = json.load(open(src, encoding='utf-8'))
    works, order, unparsed, denom = {}, [], [], 0
    for o in d['notes']:
        a_, p_ = (ART, PUBP) if STYLE == 'publisher' else (ART2, PLYR)
        denom += len(p_.findall(o['text'])) + len(a_.findall(o['text']))
        for c in citations(o['text']):
            ref = f"{o['chapter'].split(':')[0]}#{o['n']}"
            if c['type'] == 'unparsed': c['note'] = ref; unparsed.append(c); continue
            if not c.get('title') or len(c['title']) < 4: c['note'] = ref; c['type'] = 'unparsed'; unparsed.append(c); continue
            key = surname(c.get('author', '')) + '|' + norm(c['title'])
            if key not in works:
                c.update({'key': key, 'notes': [ref], 'flags': []})
                if (not c.get('author') and not c.get('editors')) or (c.get('author') and (len(c['author'].split()) < 2 or len(c['author']) > 70)): c['flags'].append('author-suspect')
                if re.match(r'^[A-Z][a-z]+ \d{1,2}, \d{4}|^\d{4}', c['title']) or re.search(r'\b(January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}, 1[678]\d\d', c['title']): c['flags'].append('looks-like-document')
                if len(c['title']) > 200 or c['title'].count('"') % 2: c['flags'].append('title-suspect')
                if re.search(r'\d[sSoOlI]\d|\b[Il]\d{3}\b', c['title']): c['flags'].append('ocr-digit-suspect')
                works[key] = c; order.append(key)
            elif ref not in works[key]['notes']: works[key]['notes'].append(ref)
    alltext = ' '.join(o['text'] for o in d['notes'])
    for k in order:
        w = works[k]; sn = w['author'].split(' and ')[0].split(',')[0].split(' ')[-1] if w.get('author') else ''
        short = ' '.join(re.split(r'[:,]', w['title'])[0].split(' ')[:2])
        w['mentions'] = len(re.findall(re.escape(sn) + r', (?:eds?\., )?"?' + re.escape(short), alltext)) if sn else 0
    recs = [works[k] for k in order]
    json.dump({'records': recs, 'unparsed': unparsed}, open(dst, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    n_full = sum(len(r['notes']) for r in recs)
    print('full-citation patterns in text', denom, '| turned into record citations', n_full, '| unparsed', len(unparsed))
    print('distinct works', len(recs), dict(collections.Counter(r['type'] for r in recs)))
    print('flagged', sum(bool(r['flags']) for r in recs), dict(collections.Counter(f for r in recs for f in r['flags'])))

if __name__ == '__main__':
    if len(sys.argv) > 3 and sys.argv[3] == '--place-year': STYLE = 'place-year'
    main(sys.argv[1], sys.argv[2])
