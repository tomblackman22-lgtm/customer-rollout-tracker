-- One row per site per day, from the site's contract date to the as-of date.
-- Activity before go-live is kept in the raw counts, but the live_* columns count only
-- activity on or after go-live.
CREATE OR REPLACE TABLE site_days AS
WITH spine AS (
    SELECT s.site_id, CAST(t.d AS DATE) AS day
    FROM site_status AS s,
        generate_series(
            CAST(s.contract_signed AS TIMESTAMP),
            CAST(getvariable('as_of') AS TIMESTAMP),
            INTERVAL 1 DAY
        ) AS t(d)
),
o AS (
    SELECT site_id, day, count(*) AS orders, sum(lines) AS lines
    FROM stg_orders
    GROUP BY site_id, day
),
l AS (
    SELECT site_id, day, count(*) AS users_logged_in
    FROM stg_logins
    GROUP BY site_id, day
),
t AS (
    SELECT site_id, CAST(opened_at AS DATE) AS day, count(*) AS tickets_opened
    FROM stg_tickets
    GROUP BY site_id, day
),
daily AS (
    SELECT
        spine.site_id,
        spine.day,
        s.go_live IS NOT NULL AND spine.day >= s.go_live AS is_live,
        CASE WHEN s.go_live IS NOT NULL AND spine.day >= s.go_live
            THEN spine.day - s.go_live END AS days_live,
        coalesce(o.orders, 0) AS orders,
        coalesce(o.lines, 0) AS lines,
        coalesce(l.users_logged_in, 0) AS users_logged_in,
        coalesce(t.tickets_opened, 0) AS tickets_opened,
        s.expected_weekly_orders
    FROM spine
    JOIN site_status AS s USING (site_id)
    LEFT JOIN o USING (site_id, day)
    LEFT JOIN l USING (site_id, day)
    LEFT JOIN t USING (site_id, day)
),
-- Distinct users who logged in on or after go-live, in the 7 days ending on each live day.
users_7d AS (
    SELECT d.site_id, d.day, count(DISTINCT g.user_id) AS live_users_7d
    FROM daily AS d
    JOIN site_status AS s USING (site_id)
    JOIN stg_logins AS g
        ON g.site_id = d.site_id
        AND g.day BETWEEN d.day - 6 AND d.day
        AND g.day >= s.go_live
    WHERE d.is_live
    GROUP BY d.site_id, d.day
)
SELECT
    daily.site_id,
    daily.day,
    daily.is_live,
    daily.days_live,
    daily.orders,
    daily.lines,
    daily.users_logged_in,
    daily.tickets_opened,
    sum(CASE WHEN daily.is_live THEN daily.orders ELSE 0 END) OVER w7 AS live_orders_7d,
    coalesce(u.live_users_7d, 0) AS live_users_7d,
    sum(daily.orders) OVER w28 AS orders_28d,
    -- Order rate vs expected: only once the site has been live for a full 28 days.
    CASE WHEN daily.days_live >= 27
        THEN sum(daily.orders) OVER w28 / (daily.expected_weekly_orders * 4.0)
    END AS order_rate_vs_expected
FROM daily
LEFT JOIN users_7d AS u USING (site_id, day)
WINDOW
    w7 AS (PARTITION BY daily.site_id ORDER BY daily.day ROWS BETWEEN 6 PRECEDING AND CURRENT ROW),
    w28 AS (PARTITION BY daily.site_id ORDER BY daily.day ROWS BETWEEN 27 PRECEDING AND CURRENT ROW)
ORDER BY daily.site_id, daily.day;
