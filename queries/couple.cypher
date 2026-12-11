// What two sources share. $a, $b: Source names.
// score is Salton's cosine: shared / sqrt(works cited by a * works cited by b).
// When a list is partial, shared is a minimum, and nothing is said about what is absent.
MATCH (a:Source {name: $a}), (b:Source {name: $b})
OPTIONAL MATCH (a)-[:CITES|CITES_UNVERIFIED]->(x:Work)
WITH a, b, count(DISTINCT x) AS na
OPTIONAL MATCH (b)-[:CITES|CITES_UNVERIFIED]->(y:Work)
WITH a, b, na, count(DISTINCT y) AS nb
OPTIONAL MATCH (a)-[:CITES|CITES_UNVERIFIED]->(w:Work)<-[:CITES|CITES_UNVERIFIED]-(b)
WITH a, b, na, nb, w ORDER BY w.title
WITH a, b, na, nb, collect(DISTINCT w) AS ws
WITH a, b, na, nb, [x IN ws | x.title] AS titles, size(ws) AS k,
     EXISTS { (a)-[:CITES|CITES_UNVERIFIED]->(:Work)<-[:IS]-(b) } AS ab,
     EXISTS { (b)-[:CITES|CITES_UNVERIFIED]->(:Work)<-[:IS]-(a) } AS ba,
     a.complete AND b.complete AS whole
RETURN a.name AS a, b.name AS b,
       CASE WHEN whole THEN toString(k) WHEN k > 0 THEN 'at least ' + toString(k) ELSE 'NOT KNOWN' END AS shared,
       CASE WHEN k > 0 OR whole THEN round(k / sqrt(toFloat(na) * nb), 4) ELSE null END AS score,
       na AS works_a, nb AS works_b,
       CASE WHEN ab THEN 'yes' WHEN a.complete THEN 'not found' ELSE 'NOT KNOWN' END AS a_cites_b,
       CASE WHEN ba THEN 'yes' WHEN b.complete THEN 'not found' ELSE 'NOT KNOWN' END AS b_cites_a,
       CASE WHEN whole THEN 'complete'
            ELSE 'INCOMPLETE: ' + reduce(t = '', s IN [x IN [a, b] WHERE NOT x.complete] |
                 t + CASE WHEN t = '' THEN '' ELSE '; ' END + s.name + ' (' + s.capture_method + ')') END AS status,
       titles;
