// Creates the whole graph from one JSON parameter, $g, in one session.
// Run by build/build.py against an empty vault/.
CREATE CONSTRAINT source_name IF NOT EXISTS FOR (n:Source) REQUIRE n.name IS UNIQUE;
CREATE CONSTRAINT work_name IF NOT EXISTS FOR (n:Work) REQUIRE n.name IS UNIQUE;
CREATE CONSTRAINT author_name IF NOT EXISTS FOR (n:Author) REQUIRE n.name IS UNIQUE;
CREATE CONSTRAINT container_name IF NOT EXISTS FOR (n:Container) REQUIRE n.name IS UNIQUE;
UNWIND $g.sources AS row CREATE (n:Source) SET n = row;
UNWIND $g.works AS row CREATE (n:Work) SET n = row;
UNWIND $g.authors AS row CREATE (n:Author) SET n = row;
UNWIND $g.containers AS row CREATE (n:Container) SET n = row;
UNWIND $g.`is` AS row MATCH (a:Source {name: row.a}), (b:Work {name: row.b}) CREATE (a)-[:IS]->(b);
UNWIND $g.cites AS row MATCH (a:Source {name: row.a}), (b:Work {name: row.b}) CREATE (a)-[:CITES]->(b);
UNWIND $g.cites_unverified AS row MATCH (a:Source {name: row.a}), (b:Work {name: row.b}) CREATE (a)-[:CITES_UNVERIFIED]->(b);
// An author link is plain; only an editor link has a role. A vault cannot be reopened from its
// notes when every link of a type has properties, so BY needs plain links.
UNWIND [x IN $g.`by` WHERE x.role = 'author'] AS row MATCH (a:Work {name: row.a}), (b:Author {name: row.b}) CREATE (a)-[:BY]->(b);
UNWIND [x IN $g.`by` WHERE x.role = 'editor'] AS row MATCH (a:Work {name: row.a}), (b:Author {name: row.b}) CREATE (a)-[:BY {role: 'editor'}]->(b);
UNWIND $g.`in` AS row MATCH (a:Work {name: row.a}), (b:Container {name: row.b}) CREATE (a)-[:IN]->(b);
MATCH (n) RETURN labels(n)[0] AS label, count(*) AS nodes ORDER BY label;
MATCH ()-[r]->() RETURN type(r) AS type, count(*) AS relationships ORDER BY type;
