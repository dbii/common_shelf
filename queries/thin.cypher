// Premises that rest on one source, and how much reading the sources of the others share.
// Sources that share much of their reading are less independent support than their number suggests.
// overlap: each pair of a premise's sources, with Salton's cosine as in couple.
MATCH (p:Premise)
OPTIONAL MATCH (p)-[:RESTS_ON]->(s:Source)
WITH p, s ORDER BY s.name
WITH p, collect(s) AS srcs
WITH p, srcs, reduce(acc = [], i IN range(0, size(srcs) - 2) |
                acc + [j IN range(i + 1, size(srcs) - 1) | [srcs[i], srcs[j]]]) AS pairs
UNWIND CASE WHEN size(pairs) = 0 THEN [null] ELSE pairs END AS pair
WITH p, srcs, pair[0] AS a, pair[1] AS b
WITH p, srcs, a, b,
     CASE WHEN a IS NULL THEN 0 ELSE COUNT { (a)-[:CITES|CITES_UNVERIFIED]->(:Work) } END AS na,
     CASE WHEN a IS NULL THEN 0 ELSE COUNT { (b)-[:CITES|CITES_UNVERIFIED]->(:Work) } END AS nb,
     CASE WHEN a IS NULL THEN 0
          ELSE COUNT { (a)-[:CITES|CITES_UNVERIFIED]->(:Work)<-[:CITES|CITES_UNVERIFIED]-(b) } END AS k
WITH p, srcs, a, b, k,
     CASE WHEN na > 0 AND nb > 0 THEN round(k / sqrt(toFloat(na) * nb), 4) END AS score,
     CASE WHEN a IS NULL THEN null
          WHEN na = 0 OR nb = 0 THEN a.name + ' and ' + b.name + ': NOT KNOWN, '
               + CASE WHEN na = 0 THEN a.name ELSE b.name END + ' has no citations captured'
          ELSE a.name + ' and ' + b.name + ': ' + CASE WHEN a.complete AND b.complete THEN '' ELSE 'at least ' END
               + toString(k) + ' shared, score ' + toString(round(k / sqrt(toFloat(na) * nb), 4)) END AS line
ORDER BY score DESC, line
WITH p, srcs, collect(line) AS overlap, max(score) AS highest
RETURN p.name AS premise, p.statement AS statement, size(srcs) AS sources,
       [s IN srcs | s.name] AS rests_on, overlap, highest AS highest_score,
       CASE WHEN size(srcs) = 0 THEN 'rests on no source'
            WHEN size(srcs) = 1 THEN 'one source'
            WHEN any(x IN overlap WHERE x CONTAINS 'NOT KNOWN')
                 THEN 'INCOMPLETE: not every source is captured, so how far they share reading is not known'
            WHEN any(s IN srcs WHERE NOT s.complete)
                 THEN 'INCOMPLETE: ' + [s IN srcs WHERE NOT s.complete][0].name + ' is a partial list; shared counts are minimums'
            ELSE 'complete' END AS status
ORDER BY sources, highest_score DESC, premise;
