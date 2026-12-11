// The older works that the most sources rest on.
// $before: a year. Works first published before it, cited by two or more sources.
// The year is the earliest edition any citation mentions.
MATCH (x:Source) WHERE NOT x.complete
WITH count(x) AS partial
MATCH (s:Source)-[:CITES|CITES_UNVERIFIED]->(w:Work)
WHERE w.first_year < $before
WITH partial, w, s ORDER BY s.name
WITH partial, w, collect(s.name) AS cited_by,
     [x IN collect(CASE WHEN s.complete THEN null ELSE s.name END) WHERE x IS NOT NULL] AS open
WHERE size(cited_by) >= 2
RETURN w.title AS title, CASE WHEN w.primary THEN 'primary (model-tagged, from the White sample)' END AS material,
       w.first_year AS first_published, size(cited_by) AS sources, cited_by,
       CASE WHEN size(open) > 0 THEN 'INCOMPLETE: ' + open[0] + ' is a partial list; ' ELSE '' END
         + 'at least ' + toString(size(cited_by)) + ', ' + toString(partial) + ' sources not fully captured' AS status
ORDER BY sources DESC, first_published, title;
