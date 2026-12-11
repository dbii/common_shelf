"""The books and articles on the shelf (docs/shelf.md), plus Ethridge."""

_ROWS = [
    # slug, author (surname first), title, year, topic, type
    ("white-1991", "White, Richard", "The Middle Ground", 1991,
     "Brokerage between empires and Native nations in the Great Lakes", "book"),
    ("dowd-1992", "Dowd, Gregory Evans", "A Spirited Resistance", 1992,
     "Pan-Indian unity movements, 1745–1815", "book"),
    ("hamalainen-2022", "Hämäläinen, Pekka", "Indigenous Continent", 2022,
     "Indigenous power across the continent", "book"),
    ("calloway-1995", "Calloway, Colin G.", "The American Revolution in Indian Country", 1995,
     "The Revolution inside Native homelands", "book"),
    ("calloway-2006", "Calloway, Colin G.", "The Scratch of a Pen", 2006, "1763 as the hinge", "book"),
    ("calloway-2014", "Calloway, Colin G.", "The Victory with No Name", 2014, "St. Clair's Defeat, 1791", "book"),
    ("taylor-2010", "Taylor, Alan", "The Civil War of 1812", 2010,
     "The War of 1812 and the barrier-state proposal at Ghent", "book"),
    ("witgen-2012", "Witgen, Michael", "An Infinity of Nations", 2012, "Anishinaabe sovereignty", "book"),
    ("mcdonnell-2015", "McDonnell, Michael A.", "Masters of Empire", 2015,
     "Great Lakes nations and the balance of power", "book"),
    ("sleeper-smith-2018", "Sleeper-Smith, Susan", "Indigenous Prosperity and American Conquest", 2018,
     "The Ohio Valley economy", "book"),
    ("sugden-1997", "Sugden, John", "Tecumseh: A Life", 1997, "Tecumseh's confederacy", "book"),
    ("richter-2001", "Richter, Daniel K.", "Facing East from Indian Country", 2001,
     "A Native-centred view of early America", "book"),
    ("dowd-2002", "Dowd, Gregory Evans", "War under Heaven", 2002, "Pontiac's War", "book"),
    ("furstenberg-2008", "Furstenberg, François",
     "The Significance of the Trans-Appalachian Frontier in Atlantic History", 2008,
     "1754–1815 as one long war for the West", "article"),
    ("ethridge-2010", "Ethridge, Robbie", "From Chicaza to Chickasaw", 2010,
     "The Southeast, 1540–1715", "book"),
]

_CAPTURE = {  # slug: (complete, capture method)
    "ethridge-2010": (True, "OCR and bibliography parser"),
    "furstenberg-2008": (True, "model extraction, titles checked in code"),
    "calloway-2006": (True, "OCR and endnote parser"),
    "dowd-1992": (True, "OCR and endnote parser"),
    "white-1991": (False, "partial sample; 11 citations checked by hand"),
}

SOURCES = []
for slug, author, title, year, role, kind in _ROWS:
    complete, method = _CAPTURE.get(slug, (False, "not captured"))
    SOURCES.append({"name": slug, "author": author, "title": title, "year": year, "role": role,
                    "type": kind, "complete": complete, "capture_method": method,
                    "on_shelf": slug != "ethridge-2010"})
