#!/usr/bin/env python3
"""Split OCR lines of a book's endnotes section into numbered notes per chapter.

Usage: segment_notes.py <ocr.tsv> <out.json>
Notes restart at each chapter heading. A note starts on a line "N. text" where N
continues the sequence; OCR confusions in the number (I/l for 1, O for 0) are repaired.
"""
import csv, json, re, sys, collections

HEAD = re.compile(r'^(INTRODUCTION|EPILOGUE|CONCLUSION|PROLOGUE|CHAPTER\s+[\dIVXLl]+\s*:?.*|Preface|Introduction|Epilogue|Conclusion|Afterword\b.{0,60}|(?:One|Two|Three|Four|Five|Six|Seven|Eight|Nine|Ten|Eleven|Twelve)\. [A-Z].{0,70})$')
SKIP = re.compile(r'^(Notes to Pages? [\dIl\-–]+|NOTES TO PAGES .{1,14}|\(?[\dIlSO]{3}\)?|\w{0,3}opyrigh\w+ Material|Notes|[<>]{4,}|["\'.,]{1,2})$')
NUM = re.compile(r'^([\dIlOгSs]{1,3})\. ?(?=\S)')

def fixnum(s): return int(s.replace('I', '1').replace('l', '1').replace('г', '1').replace('O', '0').replace('S', '5').replace('s', '5'))

def join(lines):
    out = ''
    for t in lines:
        t = t.replace('“', '"').replace('”', '"').replace('’', "'").replace('‘', "'")
        if re.search(r'[A-Za-zé]-$', out) and t[:1].islower(): out = out[:-1] + t
        else: out = (out + ' ' + t).strip()
    return re.sub(r'\s+', ' ', out)

def main(src, dst):
    pg = collections.OrderedDict()
    for r in csv.reader(open(src, encoding='utf-8'), delimiter='\t', quoting=csv.QUOTE_NONE):
        pg.setdefault(r[0], []).append((float(r[2]), float(r[3]), r[5].strip()))
    notes, chapter, expect, cur, pre = [], 'FRONT', 1, None, []
    for f, lines in pg.items():
        # a screenshot of a two-page spread: read the left page, then the right page
        spread = sum(1 for x, _, _ in lines if x >= 0.5) > 0.3 * len(lines)
        ordered = sorted(lines, key=lambda l: ((l[0] >= 0.5) if spread else 0, round(l[1] / 0.006), l[0]))
        # note-start lines are indented relative to continuation lines of the same page
        margins = {}
        for side in (0, 1):
            xs = sorted(round(x, 3) for x, y, _ in lines if ((x >= 0.5) == bool(side) if spread else side == 0) and 0.07 < y < 0.93)
            if xs: margins[side] = xs[len(xs) // 10]          # robust left margin
        for x, y, t in ordered:
            side = int(x >= 0.5) if spread else 0
            indented = (x - margins.get(side, x)) > 0.008
            if SKIP.match(t) and (y < 0.09 or y > 0.9 or 'Material' in t or t == 'Notes' or len(t) < 3 or '<<' in t): continue
            if HEAD.match(t):
                if cur: notes.append(cur)
                cur, chapter, expect = None, re.sub(r'\s+', ' ', t), 1; continue
            n = NUM.match(t)
            restart = bool(n) and indented and fixnum(n.group(1)) == 1 and expect > 4
            if restart:
                if cur: notes.append(cur)
                cur, chapter, expect = None, f'(unlabelled chapter after {chapter[:24]})', 1
            if n and (0 <= fixnum(n.group(1)) - expect <= 2 or (indented and 0 <= fixnum(n.group(1)) - expect <= 6)):
                if cur: notes.append(cur)
                cur = {'chapter': chapter, 'n': fixnum(n.group(1)), 'lines': [t[n.end():]], 'file': f}
                expect = cur['n'] + 1
            elif cur: cur['lines'].append(t)
            else: pre.append(t)
    if cur: notes.append(cur)
    out = [{'chapter': c['chapter'], 'n': c['n'], 'text': join(c['lines'])} for c in notes]
    json.dump({'preamble': join(pre), 'notes': out}, open(dst, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    per = collections.OrderedDict()
    for o in out: per.setdefault(o['chapter'], []).append(o['n'])
    for c, ns in per.items():
        miss = sorted(set(range(1, max(ns) + 1)) - set(ns))
        print(f'{c[:44]:44} notes {len(ns):3} max {max(ns):3} missing {miss}')
    print('total notes', len(out), '| longest', max(len(o['text']) for o in out))

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
