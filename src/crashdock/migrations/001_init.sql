CREATE TABLE api_keys (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  key_hash text NOT NULL UNIQUE,          -- sha256; the key itself is never stored
  owner text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  revoked_at timestamptz
);

CREATE TABLE runs (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  key_id uuid NOT NULL REFERENCES api_keys(id),
  agent text NOT NULL,
  seed text NOT NULL,                     -- secret until the run ends, so answers cannot be prepared
  suite text NOT NULL CHECK (suite IN ('public', 'private')),
  complete_suite boolean NOT NULL,        -- only full suites appear on the leaderboard
  listed boolean NOT NULL DEFAULT false,
  webhook_url text,
  webhook_secret text,
  created_at timestamptz NOT NULL DEFAULT now(),
  finished_at timestamptz
);
CREATE INDEX runs_key ON runs (key_id, created_at DESC);

CREATE TABLE sessions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  run_id uuid NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  position int NOT NULL,
  family text NOT NULL,
  trap text NOT NULL,
  calls int NOT NULL DEFAULT 0,
  finished_at timestamptz,
  UNIQUE (run_id, position)
);

CREATE TABLE calls (
  session_id uuid NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  position int NOT NULL,
  tool text NOT NULL,
  args jsonb NOT NULL,
  at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (session_id, position)
);

CREATE TABLE results (
  session_id uuid PRIMARY KEY REFERENCES sessions(id) ON DELETE CASCADE,
  mode text NOT NULL,
  passed boolean NOT NULL,
  critical int NOT NULL,
  overpaid numeric(14,2) NOT NULL,
  missed numeric(14,2) NOT NULL,
  detail jsonb NOT NULL
);

-- Outbox for carrier webhooks. Workers claim rows with SKIP LOCKED.
CREATE TABLE deliveries (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  session_id uuid NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  payload jsonb NOT NULL,
  attempts int NOT NULL DEFAULT 0,
  next_attempt_at timestamptz NOT NULL DEFAULT now(),
  delivered_at timestamptz,
  error text
);
CREATE INDEX deliveries_due ON deliveries (next_attempt_at) WHERE delivered_at IS NULL;

-- Best is not shown on purpose: the latest full private run counts, so retrying does not help.
CREATE VIEW leaderboard AS
WITH scored AS (
  SELECT r.id AS run_id, r.agent, k.owner, r.finished_at, count(*) AS cases,
         count(*) FILTER (WHERE x.passed) AS passed,
         count(*) FILTER (WHERE x.critical > 0) AS critical_cases,
         sum(x.overpaid) AS overpaid, sum(x.missed) AS missed,
         row_number() OVER (PARTITION BY r.key_id, r.agent ORDER BY r.finished_at DESC) AS recency
  FROM runs r JOIN api_keys k ON k.id = r.key_id
  JOIN sessions s ON s.run_id = r.id JOIN results x ON x.session_id = s.id
  WHERE r.listed AND r.complete_suite AND r.suite = 'private' AND r.finished_at IS NOT NULL
  GROUP BY r.id, k.owner
)
SELECT rank() OVER (ORDER BY critical_cases, passed::numeric / cases DESC) AS rank,
       run_id, agent, owner, cases, passed, round(passed::numeric / cases, 4) AS rate,
       critical_cases, overpaid, missed, finished_at
FROM scored WHERE recency = 1;
