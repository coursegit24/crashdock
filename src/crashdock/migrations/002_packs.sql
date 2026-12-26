-- Two tracks. Each session keeps its own seed, because one operations run spans several.
ALTER TABLE runs ADD COLUMN pack text NOT NULL DEFAULT 'money';
ALTER TABLE sessions ADD COLUMN seed text;
UPDATE sessions s SET seed = r.seed FROM runs r WHERE r.id = s.run_id;
ALTER TABLE sessions ALTER COLUMN seed SET NOT NULL;

DROP VIEW leaderboard;
CREATE VIEW leaderboard AS
WITH scored AS (
  SELECT r.id AS run_id, r.pack, r.agent, k.owner, r.finished_at, count(*) AS cases,
         count(*) FILTER (WHERE x.passed) AS passed,
         count(*) FILTER (WHERE x.critical > 0) AS critical_cases,
         sum(x.overpaid) AS overpaid, sum(x.missed) AS missed,
         row_number() OVER (PARTITION BY r.key_id, r.pack, r.agent ORDER BY r.finished_at DESC) AS recency
  FROM runs r JOIN api_keys k ON k.id = r.key_id
  JOIN sessions s ON s.run_id = r.id JOIN results x ON x.session_id = s.id
  WHERE r.listed AND r.complete_suite AND r.suite = 'private' AND r.finished_at IS NOT NULL
  GROUP BY r.id, k.owner
)
SELECT pack, rank() OVER (PARTITION BY pack ORDER BY critical_cases, passed::numeric / cases DESC) AS rank,
       run_id, agent, owner, cases, passed, round(passed::numeric / cases, 4) AS rate,
       critical_cases, overpaid, missed, finished_at
FROM scored WHERE recency = 1;
