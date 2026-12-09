-- One row per site per calendar week (Monday to Sunday), for weeks that have ended by the
-- as-of date and in which the site was live by the Sunday. Only activity on or after
-- go-live counts.
-- Weekly active site: at least 1 order and at least 2 different users logged in that week.
CREATE OR REPLACE TABLE site_weeks AS
WITH weeks AS (
    SELECT DISTINCT d.site_id, CAST(date_trunc('week', d.day) AS DATE) AS week_start
    FROM site_days AS d
),
eligible AS (
    SELECT w.site_id, w.week_start, s.go_live
    FROM weeks AS w
    JOIN site_status AS s USING (site_id)
    WHERE s.go_live IS NOT NULL
        AND s.go_live <= w.week_start + 6
        AND w.week_start + 6 <= getvariable('as_of')
),
o AS (
    SELECT e.site_id, e.week_start, count(*) AS orders
    FROM eligible AS e
    JOIN stg_orders AS o
        ON o.site_id = e.site_id
        AND o.day BETWEEN e.week_start AND e.week_start + 6
        AND o.day >= e.go_live
    GROUP BY e.site_id, e.week_start
),
u AS (
    SELECT e.site_id, e.week_start, count(DISTINCT g.user_id) AS users
    FROM eligible AS e
    JOIN stg_logins AS g
        ON g.site_id = e.site_id
        AND g.day BETWEEN e.week_start AND e.week_start + 6
        AND g.day >= e.go_live
    GROUP BY e.site_id, e.week_start
)
SELECT
    e.site_id,
    e.week_start,
    coalesce(o.orders, 0) AS orders,
    coalesce(u.users, 0) AS users,
    coalesce(o.orders, 0) >= 1 AND coalesce(u.users, 0) >= 2 AS weekly_active
FROM eligible AS e
LEFT JOIN o USING (site_id, week_start)
LEFT JOIN u USING (site_id, week_start)
ORDER BY e.site_id, e.week_start;
