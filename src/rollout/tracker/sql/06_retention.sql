-- Retention at week N (N = 4, 8, 12). A site's Nth week after go-live is the 7 days from
-- go-live + 7(N-1) to go-live + 7N - 1. A site is counted only once that week has ended by
-- the as-of date. It is retained if it was weekly active in that week: at least 1 order and
-- at least 2 different users logged in.
CREATE OR REPLACE TABLE site_retention AS
WITH windows AS (
    SELECT
        s.site_id,
        n.week_n,
        s.go_live + 7 * (n.week_n - 1) AS week_from,
        s.go_live + 7 * n.week_n - 1 AS week_to
    FROM site_status AS s
    CROSS JOIN (VALUES (4), (8), (12)) AS n(week_n)
    WHERE s.go_live IS NOT NULL
        AND s.go_live + 7 * n.week_n - 1 <= getvariable('as_of')
),
o AS (
    SELECT w.site_id, w.week_n, count(*) AS orders
    FROM windows AS w
    JOIN stg_orders AS o ON o.site_id = w.site_id AND o.day BETWEEN w.week_from AND w.week_to
    GROUP BY w.site_id, w.week_n
),
u AS (
    SELECT w.site_id, w.week_n, count(DISTINCT g.user_id) AS users
    FROM windows AS w
    JOIN stg_logins AS g ON g.site_id = w.site_id AND g.day BETWEEN w.week_from AND w.week_to
    GROUP BY w.site_id, w.week_n
)
SELECT
    w.site_id,
    w.week_n,
    w.week_from,
    w.week_to,
    coalesce(o.orders, 0) AS orders,
    coalesce(u.users, 0) AS users,
    coalesce(o.orders, 0) >= 1 AND coalesce(u.users, 0) >= 2 AS retained
FROM windows AS w
LEFT JOIN o USING (site_id, week_n)
LEFT JOIN u USING (site_id, week_n)
ORDER BY w.site_id, w.week_n;

CREATE OR REPLACE TABLE retention AS
SELECT
    n.week_n,
    count(r.site_id) AS sites_eligible,
    count(r.site_id) FILTER (WHERE r.retained) AS sites_retained,
    CASE WHEN count(r.site_id) > 0
        THEN count(r.site_id) FILTER (WHERE r.retained) / count(r.site_id)
    END AS retention_share
FROM (VALUES (4), (8), (12)) AS n(week_n)
LEFT JOIN site_retention AS r USING (week_n)
GROUP BY n.week_n
ORDER BY n.week_n;
