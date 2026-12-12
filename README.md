# Common Shelf

Common Shelf is a graph of what a shelf of history books cite. Each book's reference list can be read on its own; the graph answers questions that need several at once. Which older works do several of the books rest on? Which two books share the most reading, although neither cites the other? Through which works are two books connected?

The shelf is fourteen works on the contest for the trans-Appalachian West, 1754–1814, the reading behind a personal research project on that period. They are listed in [`docs/shelf.md`](docs/shelf.md). Their reference lists are not in Crossref or OpenAlex, so the citations were extracted from copies the project's author holds. Only citation metadata is published: author, title, year, kind, place, publisher and container. No page images or page text.

The store is a Relate markdown vault in [`vault/`](vault/): one note per source, work, author and container, with relationships as links in each note's frontmatter.

Built for the Relate by Neo4j Hackathon. Work on it began on 2026-11-29.

**Demo video (2 minutes):** https://youtu.be/Pw3wHBIGN2A

## Try it

You need Python 3 and the `relate` command, version 1.5.0, on your `PATH` ([install guide](https://relatedb.ai/docs/get-started/install/); `relate --version` should print `Relate v1.5.0`). Nothing else: no packages, no API key, no Docker.

```sh
git clone https://github.com/dbii/common_shelf.git
cd common_shelf
scripts/shelf shared 3
```

The first command on a fresh clone opens the vault once to build Relate's engine state, then answers. Every command after that opens the vault read-only.

```
Adair's History of the American Indians, 1775
    first_published: 1775
    sources: 3
    cited_by: calloway-2006, dowd-1992, ethridge-2010
    status: at least 3, 11 sources not fully captured
...
The Middle Ground: Indians, Empires, and Republics in the Great Lakes Region, 1650–1815
    first_published: 1991
    sources: 3
    cited_by: calloway-2006, ethridge-2010, furstenberg-2008
    status: at least 3, 11 sources not fully captured

4 rows
```

## Commands

| Command | Answers |
|---|---|
| `scripts/shelf sources` | The fifteen sources, how they were captured, whether their list is complete, and how many works each cites |
| `scripts/shelf shared [N]` | Works cited by N or more sources (default 2), with the sources that cite them |
| `scripts/shelf couple A B` | What two sources share, scored by Salton's cosine (shared works divided by the square root of the product of each list's size), and whether either cites the other |
| `scripts/shelf path A B` | The shortest chains of shared reading between two sources or works |
| `scripts/shelf foundations [YEAR]` | The older works that the most sources rest on: works first published before YEAR (default 1950) and cited by two or more sources |
| `scripts/shelf solo [SOURCE]` | How much of each source's reading no other captured source shares; with a source, the works only it cites |
| `scripts/shelf thin` | Premises that rest on one source, and for the others, how much reading their sources share |

Add `--json` to any command for one JSON object per row. Sources are named by slug, such as `dowd-1992`; `scripts/shelf sources` lists them. Each command runs a Cypher file in [`queries/`](queries/), which can also be run directly:

```sh
relate query -d vault --read-only --param n=3 < queries/shared.cypher
```

### An example: shared reading without citation

Dowd's *A Spirited Resistance* does not cite White's *The Middle Ground*, but the two rest on much of the same reading:

```
$ scripts/shelf couple dowd-1992 white-1991
dowd-1992
    b: white-1991
    shared: at least 12
    score: 0.092
    works_a: 233
    works_b: 73
    a_cites_b: not found
    b_cites_a: NOT KNOWN
    status: INCOMPLETE: white-1991 (partial sample; 11 citations checked by hand)
    titles:
      - Beyond the Covenant Chain: The Iroquois and Their Neighbors in Indian North America, 1600–1800
      ...
```

Dowd's list is complete, so "not found" means Dowd does not cite White. White's list is a sample, so the graph does not say whether White cites Dowd, and twelve is a minimum. Eleven of the twelve shared works were checked by hand in White's book.

### Complete and incomplete answers

Only five of the fifteen sources have been captured, and one of those only in part. A graph built from partial lists must not treat a missing link as evidence of absence. Every query reads each source's `complete` flag:

- A count that involves a partial list says "at least".
- A row that rests on a partial list is labelled `INCOMPLETE`, naming the list.
- A question about absence that a partial list cannot settle is answered `NOT KNOWN`, never "none" or "not found".

The labels are written by the Cypher itself, so they appear however the queries are run.

## How this uses Relate, and why

**Mode:** directory (a markdown vault in `vault/`), as the primary store. **Store:** [`vault/`](vault/). **Relate version:** 1.5.0.

The vault is not an export. Relate wrote every note when the graph was built, and Relate reads the same notes back each time a query runs. The repository commits the notes only; Relate's engine state (`vault/.relate/`) is rebuilt from them on first open.

Why a vault: the graph is a reading list, and a reading list should be something a person can open, read and correct by hand. Each work is a short Markdown note with YAML frontmatter and `[[wikilinks]]` to the sources that cite it, its authors and the journal or volume it appeared in, so `vault/` can be read as a folder of linked notes and browsed in a notes application, and Cypher queries the same files. A corrected note is read at the next open. (We have checked that Relate reads hand-edited notes, and that the vault opens and browses as linked notes in Obsidian.)

Design choices that follow from the vault:

- **Verification is the relationship type.** `CITES` is a citation captured by a parser or verified in code; `CITES_UNVERIFIED` is model output not checked against the page. A query can be limited to checked evidence by naming `CITES` alone, and no query filters paths by a relationship property.
- **Completeness and capture method sit on each `Source`**, where the queries read them.
- **Every key is a slug in `name`.** Titles are stored intact in `title`.
- **The build runs in one Relate session.** [`build/load.cypher`](build/load.cypher) takes the whole graph as one JSON parameter (`relate query --fetch-params`) and creates every node and relationship. The vault is rebuilt by deleting it and loading again, never patched.

### For an assistant: read-only MCP

Relate can serve the vault over MCP, read-only, so an assistant can query the graph but not change it:

```sh
scripts/shelf sources                              # once, on a fresh clone
relate serve -d vault --mcp stdio --read-only
```

It offers two tools, `read_cypher` and `get_schema`. Any file in `queries/` can be sent to `read_cypher` with its parameters. Writes are refused.

## What is in the graph

```
(:Source)-[:CITES]->(:Work)               a citation captured by a parser or verified in code
(:Source)-[:CITES_UNVERIFIED]->(:Work)    a citation from model output, not checked against the page
(:Source)-[:IS]->(:Work)                  a shelf source is also a work others can cite
(:Work)-[:BY]->(:Author)                  plain link for an author; role: editor for an editor
(:Work)-[:IN]->(:Container)               the journal or edited volume a work appeared in
(:Premise)-[:RESTS_ON]->(:Source)         a historical statement and the shelf books it rests on
```

| Notes | Count | Relationships | Count |
|---|---|---|---|
| Source | 15 | CITES | 1,161 |
| Work | 1,186 | CITES_UNVERIFIED | 67 |
| Author | 884 | BY | 1,327 |
| Container | 243 | IN | 470 |
| Premise | 12 | IS | 15 |
| | | RESTS_ON | 19 |

`IS` links each source to the work note for itself, so whether one shelf book cites another is a one-step fact.

### Captured sources

| Source | Captured by | Works cited | List |
|---|---|---|---|
| Ethridge, *From Chicaza to Chickasaw* (2010) | OCR and bibliography parser | 492 | Complete. Outside the shelf and the period; included for its reading on the Southeast |
| Calloway, *The Scratch of a Pen* (2006) | OCR and endnote parser | 284 | Complete |
| Dowd, *A Spirited Resistance* (1992) | OCR and endnote parser | 233 | Complete |
| Furstenberg, "The Significance of the Trans-Appalachian Frontier in Atlantic History" (2008) | Model extraction; titles checked in code against two text extractions of the article | 146 | Complete. 141 titles found in both extractions (`CITES`); 5 not found (`CITES_UNVERIFIED`) |
| White, *The Middle Ground* (1991) | Model extraction from a sample of footnotes | 73 | Partial. 11 citations checked by hand |

The other ten shelf works have no citations captured yet. Every query treats them as unknown, not empty.

## Premises

[`vault/Premise/`](vault/Premise/) holds twelve one-sentence historical statements from the research project behind the shelf, such as "The wars for the trans-Appalachian West between 1754 and 1815 were one connected struggle, not a series of separate wars." Each links to the shelf books it rests on.

A statement supported by three books is only as strong as three independent supports if the books do not all rest on the same reading. `scripts/shelf thin` reports the premises that rest on one book. For the others, it gives each pair of supporting books with their shared works and cosine score, as in `couple`.

Today six premises rest on one book. Each of the other six rests on at least one book whose citations are not captured, so `thin` answers that how far their sources overlap is not known. Capturing more of the shelf is what would let it answer.

The premise notes were written by hand, not built from data, and Relate reads them at the next open like any edited note. The `RESTS_ON` links record the author's reading of which books support each statement. They are not citations and have not been checked against the books.

## Limits, and how far to trust the numbers

- **Small overlap.** The books share little: 48 works are cited by two or more sources and 4 by three. The highest pair score is under 0.1. The graph finds this reading; it does not make it larger.
- **White's sample.** *The Middle Ground* has no bibliography. The sample covers only some of its footnotes, and was extracted by a model. 11 of its 73 citations have been found in the book by hand (listed in [`build/hand-verified.tsv`](build/hand-verified.tsv)); the other 62 are `CITES_UNVERIFIED` and remain to be verified. 7 of the 48 shared works are shared only through an unverified White citation.
- **Hand review.** The merge rules alone find 37 works in two or more sources. The other 11 come from pairs the rules sent for review and the author judged to be the same work. All 65 review decisions are in [`build/review.tsv`](build/review.tsv): 48 same, 17 different.
- **The `primary` tag.** 32 of the 1,186 works carry `primary: true`. The tag comes from the extraction model's own headings for White's footnote sample (such as "Published primary sources & collections"), not from White, and no other source is tagged. `foundations` prints it where present, labelled as model-tagged, and does not otherwise use it.
- **Extraction errors.** Parsers and OCR make mistakes. Records the parsers flagged keep their flags on the work note (`flags`). 52 records whose title field held something other than a title, such as note wording or a letter's date, were left out. In a 40-record check of Dowd, about 85% of unflagged records were correct. Some OCR errors remain in titles.
- **Merge accuracy.** Checked by hand, blind to which pairs had been merged ([`eval/merge.md`](eval/merge.md)). All 63 pairs the rules merged on their own were the same work: precision 63 of 63. A sample of 50 pairs the rules kept apart, out of 226 look-alike pairs, found no missed merges; 4 were left unsure. That is a small sample, and pairs joined by hand review are not in it.

## Compared with title matching

The same 1,265 citation records, joined four ways. Full table in [`eval/baseline.md`](eval/baseline.md).

| | Exact title | Normalised title | Merge rules | Graph |
|---|---|---|---|---|
| Works in two or more sources | 20 | 30 | 37 | 48 |
| Works in three or more sources | 0 | 1 | 2 | 4 |
| Shared works first published before 1950 | 1 | 4 | 8 | 15 |

Matching on titles also joins works that are different: its 8 wrong joins are all chapters titled "Introduction" by different authors. The graph column is the method being compared, not an answer key.

## Tests

```sh
python3 -m unittest discover tests
```

The tests copy the vault to a temporary folder, run every query through `scripts/shelf`, and check each answer twice: against fixed expected results, and against the same answer worked out in plain Python from the note files ([`tests/notes.py`](tests/notes.py)), which shares no code with the build or the queries. They also check slugs, links, the INCOMPLETE and NOT KNOWN labels, that notes hold citation metadata only, and that querying leaves the notes unchanged. Three build tests need the private input data and are skipped in a clone.

## Building the vault

The build reads the extracted citation records, which include text copied from the books and are not published. The code is here so the method can be read; it cannot be run from a clone.

```sh
python3 build/build.py
```

[`build/records.py`](build/records.py) loads the records and sets aside those whose title field is not a title. [`build/merge.py`](build/merge.py) decides which records are the same work: it merges only when a surname and the normalised title agree, or a long title agrees exactly with no conflicting name, and sends weaker matches to `build/review.tsv` for a person to decide. [`build/build.py`](build/build.py) writes the graph and loads it into a new vault in one Relate session, then puts back the hand-written premise notes. The build is deterministic; the build tests check that the same input gives the same notes.

## Layout

| Path | What |
|---|---|
| `vault/` | The store: Relate notes |
| `queries/` | The Cypher behind each command |
| `scripts/shelf` | The command-line wrapper |
| `tests/` | Tests against the committed vault |
| `eval/` | Title-match baseline and merge evaluation |
| `build/` | Loader, merge rules, review decisions, `load.cypher` |
| `capture/` | OCR and parsers that extracted the citations from the books |
| `docs/shelf.md` | The shelf |

## AI tools and prior work

- Gemini extracted the citations of Furstenberg's article and of the White sample. Their citations are `CITES_UNVERIFIED` unless checked: in code against the article's text for Furstenberg, by hand in the book for White.
- Claude Code wrote the parsers, the build, the queries and the tests, under the author's direction and review.
- Prior work: the shelf and the premises, from an earlier personal research project, and background reading on Relate and the contest rules.

## Licence

Code is MIT ([`LICENSE`](LICENSE)). The citation data, documentation and this README are CC BY 4.0 ([`LICENSE-CC-BY-4.0`](LICENSE-CC-BY-4.0)), attributed to "Common Shelf contributors". See [`LICENSING.md`](LICENSING.md).
