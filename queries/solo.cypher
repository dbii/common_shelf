// How much of each source's reading no other captured source shares.
// "Alone" is only ever a statement about the captured lists: status says which were compared.
MATCH (c:Source)
WITH sum(CASE WHEN c.complete THEN 1 ELSE 0 END) AS full, sum(CASE WHEN c.complete THEN 0 ELSE 1 END) AS partial
MATCH (s:Source)
OPTIONAL MATCH (s)-[:CITES|CITES_UNVERIFIED]->(w:Work)
WITH full, partial, s, w,
     CASE WHEN w IS NULL THEN null
          WHEN EXISTS { MATCH (w)<-[:CITES|CITES_UNVERIFIED]-(o:Source) WHERE o.name <> s.name } THEN 0 ELSE 1 END AS alone
WITH full, partial, s, count(w) AS cited, sum(alone) AS alone
RETURN s.name AS source, s.title AS title, cited AS works_captured,
       CASE WHEN cited = 0 THEN 'NOT KNOWN' ELSE toString(alone) END AS cited_by_no_other,
       CASE WHEN cited = 0 THEN null ELSE round(100.0 * alone / cited, 1) END AS percent,
       CASE WHEN cited = 0 THEN 'INCOMPLETE: no citations captured'
            WHEN NOT s.complete THEN 'INCOMPLETE: partial list'
            ELSE 'among the captured lists (' + toString(full) + ' full); not known for '
                 + toString(partial) + ' sources not fully captured' END AS status
ORDER BY cited = 0, percent DESC, source;
