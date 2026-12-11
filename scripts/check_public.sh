#!/bin/sh
# Fails if any file git would publish is in a private folder or matches the
# owner's private term list. Run before every commit:  sh scripts/check_public.sh
# The term list is kept outside the repository's published files; without it,
# only the path check runs.
cd "$(dirname "$0")/.." || exit 2
LIST=docs/internal/private-terms.txt
if [ -f "$LIST" ]; then
  TERMS=$(head -n 1 "$LIST")
  hits=$(git ls-files --cached --others --exclude-standard -z \
    | xargs -0 grep -I -i -n -E "$TERMS" 2>/dev/null)
  if [ -n "$hits" ]; then echo "PRIVATE TERMS FOUND:"; echo "$hits"; exit 1; fi
else
  echo "note: no term list found; path check only"
fi
bad=$(git ls-files --cached --others --exclude-standard | grep -E '^(bibliographies|work|data|docs/internal)/')
if [ -n "$bad" ]; then echo "PRIVATE PATHS WOULD BE PUBLISHED:"; echo "$bad"; exit 1; fi
echo "ok: $(git ls-files --cached --others --exclude-standard | wc -l | tr -d ' ') publishable files checked"
