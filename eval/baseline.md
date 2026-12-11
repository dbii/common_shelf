# Title matching compared with the graph

All four methods start from the same 1265 loaded records. Written by `eval/baseline.py`, which reads private data, so it cannot be rerun from a clone.

- **Exact title**: identical title strings.
- **Normalised title**: identical after removing case, punctuation, accents and a leading article.
- **Merge rules**: surname and title rules, no hand review.
- **Graph**: merge rules plus the pairs reviewed by hand. This is what `vault/` holds.

| | Exact title | Normalised title | Merge rules | Graph |
|---|---|---|---|---|
| Distinct works | 1233 | 1218 | 1216 | 1176 |
| `shared 2`: works in two or more sources | 20 | 30 | 37 | 48 |
| `shared 3`: works in three or more sources | 0 | 1 | 2 | 4 |
| `foundations`: shared works first published before 1950 | 1 | 4 | 8 | 15 |
| `couple`, `path`: source pairs (of 10) with any shared work | 9 | 9 | 9 | 9 |
| `couple calloway-2006 dowd-1992` | 3 | 4 | 6 | 11 |
| `couple calloway-2006 ethridge-2010` | 1 | 1 | 2 | 6 |
| `couple calloway-2006 furstenberg-2008` | 4 | 9 | 10 | 11 |
| `couple calloway-2006 white-1991` | 1 | 1 | 1 | 3 |
| `couple dowd-1992 ethridge-2010` | 3 | 3 | 4 | 5 |
| `couple dowd-1992 furstenberg-2008` | 1 | 2 | 3 | 3 |
| `couple dowd-1992 white-1991` | 4 | 7 | 11 | 12 |
| `couple ethridge-2010 furstenberg-2008` | 2 | 2 | 1 | 2 |
| `couple ethridge-2010 white-1991` | 1 | 3 | 3 | 3 |
| `couple furstenberg-2008 white-1991` | 0 | 0 | 0 | 0 |
| `solo`: works only calloway-2006 cites | 292 | 285 | 282 | 257 |
| `solo`: works only dowd-1992 cites | 235 | 229 | 221 | 205 |
| `solo`: works only ethridge-2010 cites | 480 | 478 | 485 | 479 |
| `solo`: works only furstenberg-2008 cites | 139 | 134 | 133 | 132 |
| `solo`: works only white-1991 cites | 67 | 62 | 58 | 55 |
| Cross-source record pairs joined | 28 | 41 | 44 | 67 |
| of those, also joined in the graph | 20 | 33 | 44 | 67 |
| joined in the graph but missed here | 47 | 34 | 23 | 0 |

## Titles that match but are not joined in the graph

- Introduction (Ian W. Brown, 2003) and Introduction (Kathleen Wilson, 2004)
- Introduction (William C. Foster, 2003) and Introduction (Kathleen Wilson, 2004)
- Introduction (Charles Hudson, 2002) and Introduction (Kathleen Wilson, 2004)
- Introduction (Charles Hudson; Carmen Chaves Tesser, 1994) and Introduction (Kathleen Wilson, 2004)
- Introduction (Alexander Moore, 1988) and Introduction (Kathleen Wilson, 2004)
- Introduction (Thomas J. Pluckhahn; Robbie Ethridge; Jerald Milanich; Marvin Smith, 2006) and Introduction (Kathleen Wilson, 2004)
- Introduction (F. Kent Reilly III; James F. Garber, 2007) and Introduction (Kathleen Wilson, 2004)
- Introduction (Craig T. Sheldon Jr, 2001) and Introduction (Kathleen Wilson, 2004)

The graph is not a perfect answer key: it is the method being compared. White's list is a partial sample, mostly unverified, so its counts are minimums.
