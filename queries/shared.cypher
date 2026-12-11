// Works cited by $n or more sources, with the sources that cite them.
// $n: whole number, 2 or more.
MATCH (x:Source) WHERE NOT x.complete
WITH count(x) AS partial
MATCH (s:Source)-[c:CITES|CITES_UNVERIFIED]->(w:Work)
WITH partial, w, s, type(c) AS evidence ORDER BY s.name
WITH partial, w, collect(s.name) AS cited_by,
     [x IN collect(CASE WHEN s.complete THEN null ELSE s.name END) WHERE x IS NOT NULL] AS open,
     [x IN collect(CASE WHEN evidence = 'CITES' THEN null ELSE s.name END) WHERE x IS NOT NULL] AS unverified
WHERE size(cited_by) >= $n
RETURN w.title AS title, w.first_year AS first_published, size(cited_by) AS sources, cited_by, unverified,
       CASE WHEN size(open) > 0 THEN 'INCOMPLETE: ' + open[0] + ' is a partial list; ' ELSE '' END
         + 'at least ' + toString(size(cited_by)) + ', ' + toString(partial) + ' sources not fully captured' AS status
ORDER BY sources DESC, size(unverified), first_published, title;
