// The works only one source cites. $source: a Source name.
MATCH (s:Source {name: $source})
OPTIONAL MATCH (s)-[c:CITES|CITES_UNVERIFIED]->(w:Work)
WHERE NOT EXISTS { MATCH (w)<-[:CITES|CITES_UNVERIFIED]-(o:Source) WHERE o.name <> s.name }
RETURN coalesce(w.title, 'NOT KNOWN') AS title, w.first_year AS first_published, w.kind AS kind,
       CASE WHEN s.complete THEN 'not found in any other captured list'
            ELSE 'INCOMPLETE: ' + s.name + ' (' + s.capture_method + ')' END AS status
ORDER BY first_published, title;
