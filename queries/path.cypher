// The shortest chains of shared reading between two sources or works.
// $a, $b: names of Source or Work notes. Up to three chains of equal length.
// Each chain reads: source, work both cite, source, ... Arrows show who cites whom.
MATCH (a:Source|Work {name: $a}), (b:Source|Work {name: $b})
WHERE a <> b
OPTIONAL MATCH p = ALL SHORTEST (a)-[:CITES|CITES_UNVERIFIED|IS]-{1,8}(b)
WITH a, b, p, [s IN coalesce(nodes(p), [a, b]) WHERE s:Source AND NOT s.complete | s.name] AS open,
     size([r IN coalesce(relationships(p), []) WHERE type(r) = 'CITES_UNVERIFIED']) AS unverified
WITH a, b, p, open, unverified,
     reduce(t = a.title, i IN range(0, coalesce(length(p), 0) - 1) |
       t + CASE WHEN startNode(relationships(p)[i]) = nodes(p)[i]
                THEN ' -' + type(relationships(p)[i]) + '-> '
                ELSE ' <-' + type(relationships(p)[i]) + '- ' END
         + nodes(p)[i + 1].title) AS chain
RETURN CASE WHEN p IS NULL THEN 'NOT KNOWN: no chain in what has been captured' ELSE chain END AS chain,
       length(p) AS steps, unverified AS unverified_steps,
       CASE WHEN p IS NULL THEN 'INCOMPLETE: not every source has been captured, so no chain is not evidence of none'
            WHEN size(open) > 0 THEN 'INCOMPLETE: ' + open[0] + ' is not fully captured; a shorter chain may exist'
            ELSE 'complete' END AS status
ORDER BY unverified_steps, chain
LIMIT 3;
