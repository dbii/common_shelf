# Capture

How the citations got from the page to structured records. These scripts are published to show the method. They are not needed to use the graph, and they cannot be run from this repository alone, because the page images they read are not published.

| Script | Does |
|---|---|
| `ocr.swift` | Text recognition on page images with Apple's Vision framework (macOS only). Output is one line per text line, with its position on the page |
| `parse_bibliography.py` | Chicago-style bibliography pages to records, using the hanging indent to find entry starts |
| `parse_footnotes.py` | Journal footnotes to records, for "(Place, Year)" citations |
| `segment_notes.py` | Book endnote pages to numbered notes by chapter, including two-page spreads |
| `parse_endnotes.py` | Numbered notes to records, for "(City: Publisher, Year)" or `--place-year` citations |

These are rule parsers tuned to the citation styles of four specific works. They are not a general-purpose tool. Records the parsers are unsure of carry flags.
