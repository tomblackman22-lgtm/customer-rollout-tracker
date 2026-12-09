-- Detector inputs: one row per site per day, using only what was known on that day.
--
-- Everything here looks backwards from the day in question. Milestones count from the day
-- they were recorded. Go-live is known once its milestone is recorded, or, if none ever
-- is, from the first order. A ticket is open on a day if it was opened by then and not yet
-- closed. A test rebuilds these features as of sample days and checks nothing changes.

-- Milestones as the team would have seen them: the first record of each milestone.
CREATE OR REPLACE TABLE pit_milestones AS
SELECT
    site_id,
    milestone,
    min(occurred_on) AS occurred_on,
    min(CAST(recorded_at AS DATE)) AS known_on
FROM raw_milestones
WHERE CAST(recorded_at AS DATE) <= getvariable('as_of')
GROUP BY site_id, milestone;

-- Per user per day: login flag, for the champion signal.
CREATE OR REPLACE TABLE pit_user_days AS
WITH spine AS (
    SELECT d.site_id, d.day, u.user_id
    FROM site_days AS d
    JOIN stg_users AS u ON u.site_id = d.site_id AND u.invited_on <= d.day
),
flagged AS (
    SELECT
        spine.site_id,
        spine.day,
        spine.user_id,
        CASE WHEN g.user_id IS NULL THEN 0 ELSE 1 END AS logged_in
    FROM spine
    LEFT JOIN stg_logins AS g USING (site_id, user_id, day)
)
SELECT
    site_id,
    day,
    user_id,
    logged_in,
    -- Login days in the 28 days that ended two weeks ago (days d-41 to d-14).
    sum(logged_in) OVER (
        PARTITION BY site_id, user_id ORDER BY day ROWS BETWEEN 41 PRECEDING AND 14 PRECEDING
    ) AS login_days_prev28,
    sum(logged_in) OVER (
        PARTITION BY site_id, user_id ORDER BY day ROWS BETWEEN 13 PRECEDING AND CURRENT ROW
    ) AS login_days_14d
FROM flagged;

-- The champion on each day: the user with most login days in d-41 to d-14.
CREATE OR REPLACE TABLE pit_champion AS
SELECT
    site_id,
    day,
    arg_max(user_id, login_days_prev28 * 100000 - CAST(substr(user_id, 2) AS INT)) AS champion,
    max(login_days_prev28) AS champion_login_days_prev28,
    arg_max(login_days_14d, login_days_prev28 * 100000 - CAST(substr(user_id, 2) AS INT))
        AS champion_login_days_14d
FROM pit_user_days
GROUP BY site_id, day;

CREATE OR REPLACE TABLE site_day_features AS
WITH known AS (
    -- Running knowledge of milestones, by the day they were recorded.
    SELECT
        d.site_id,
        d.day,
        max(m.occurred_on) AS last_milestone_on,
        count(m.milestone) AS milestones_known,
        max(m.occurred_on) FILTER (WHERE m.milestone = 'go_live') AS go_live_recorded
    FROM site_days AS d
    LEFT JOIN pit_milestones AS m ON m.site_id = d.site_id AND m.known_on <= d.day
    GROUP BY d.site_id, d.day
),
first_order AS (
    SELECT site_id, min(day) AS first_order_on FROM stg_orders GROUP BY site_id
),
base AS (
    SELECT
        d.site_id,
        d.day,
        s.group_id,
        s.size_band,
        s.expected_weekly_orders,
        s.planned_go_live,
        k.last_milestone_on,
        k.milestones_known,
        coalesce(
            k.go_live_recorded,
            CASE WHEN f.first_order_on <= d.day THEN f.first_order_on END
        ) AS go_live_known,
        d.orders,
        d.users_logged_in,
        d.tickets_opened,
        -- A silent day: the site is known to be live, nobody logged in, nothing was ordered.
        coalesce(
            k.go_live_recorded,
            CASE WHEN f.first_order_on <= d.day THEN f.first_order_on END
        ) IS NOT NULL
            AND d.orders = 0 AND d.users_logged_in = 0 AS silent
    FROM site_days AS d
    JOIN site_status AS s USING (site_id)
    JOIN known AS k USING (site_id, day)
    LEFT JOIN first_order AS f USING (site_id)
),
islands AS (
    SELECT
        *,
        row_number() OVER (PARTITION BY site_id ORDER BY day)
            - row_number() OVER (PARTITION BY site_id, silent ORDER BY day) AS island
    FROM base
),
runs AS (
    -- Consecutive silent days up to and including this day (0 if today is not silent).
    SELECT
        *,
        CASE WHEN silent
            THEN row_number() OVER (PARTITION BY site_id, silent, island ORDER BY day)
            ELSE 0 END AS silent_run
    FROM islands
),
rolled AS (
    SELECT
        *,
        max(silent_run) OVER w28 AS longest_silence_28d,
        go_live_known IS NOT NULL AS live_known,
        CASE WHEN go_live_known IS NOT NULL THEN day - go_live_known END AS days_live,
        sum(orders) OVER w28 AS orders_28d,
        sum(orders) OVER w14 AS orders_14d,
        sum(orders) OVER prev56 AS orders_prev56,
        sum(users_logged_in) OVER w14 AS user_days_14d,
        sum(users_logged_in) OVER prev28 AS user_days_prev28,
        max(CASE WHEN orders > 0 THEN day END) OVER upto AS last_order_on,
        max(CASE WHEN users_logged_in > 0 THEN day END) OVER upto AS last_login_on
    FROM runs
    WINDOW
        w14 AS (PARTITION BY site_id ORDER BY day ROWS BETWEEN 13 PRECEDING AND CURRENT ROW),
        w28 AS (PARTITION BY site_id ORDER BY day ROWS BETWEEN 27 PRECEDING AND CURRENT ROW),
        prev28 AS (PARTITION BY site_id ORDER BY day ROWS BETWEEN 41 PRECEDING AND 14 PRECEDING),
        prev56 AS (PARTITION BY site_id ORDER BY day ROWS BETWEEN 69 PRECEDING AND 14 PRECEDING),
        upto AS (PARTITION BY site_id ORDER BY day ROWS UNBOUNDED PRECEDING)
),
tickets AS (
    SELECT
        r.site_id,
        r.day,
        count(t.ticket_id) FILTER (WHERE CAST(t.opened_at AS DATE) > r.day - 14)
            AS tickets_14d,
        count(t.ticket_id) FILTER (
            WHERE CAST(t.opened_at AS DATE) > r.day - 14 AND t.severity = 'high'
        ) AS high_tickets_14d,
        count(t.ticket_id) FILTER (
            WHERE t.closed_at IS NULL OR CAST(t.closed_at AS DATE) > r.day
        ) AS open_tickets,
        max(r.day - CAST(t.opened_at AS DATE)) FILTER (
            WHERE (t.closed_at IS NULL OR CAST(t.closed_at AS DATE) > r.day)
                AND t.category = 'integration'
        ) AS oldest_open_integration_days,
        count(t.ticket_id) FILTER (
            WHERE CAST(t.opened_at AS DATE) > r.day - 14 AND t.category = 'billing'
        ) AS billing_tickets_14d,
        count(t.ticket_id) FILTER (
            WHERE CAST(t.opened_at AS DATE) > r.day - 28 AND t.category = 'notice'
        ) AS notice_tickets_28d
    FROM rolled AS r
    JOIN stg_tickets AS t
        ON t.site_id = r.site_id AND CAST(t.opened_at AS DATE) <= r.day
    GROUP BY r.site_id, r.day
),
featured AS (
    SELECT
        r.site_id,
        r.day,
        r.group_id,
        r.size_band,
        r.expected_weekly_orders,
        r.live_known,
        r.days_live,
        r.go_live_known,
        r.planned_go_live,
        r.milestones_known,
        r.day - r.last_milestone_on AS days_since_milestone,
        CASE WHEN NOT r.live_known THEN r.day - r.planned_go_live END AS days_past_plan,
        r.orders_14d,
        r.orders_28d,
        CASE WHEN r.days_live >= 27
            THEN r.orders_28d / (r.expected_weekly_orders * 4.0) END AS rate_vs_expected,
        -- Own trend: the last 14 days against the 56 days before them, per day.
        CASE WHEN r.days_live >= 69 AND r.orders_prev56 > 0
            THEN (r.orders_14d / 14.0) / (r.orders_prev56 / 56.0) END AS order_trend,
        CASE WHEN r.days_live >= 41 AND r.user_days_prev28 > 0
            THEN (r.user_days_14d / 14.0) / (r.user_days_prev28 / 28.0) END AS login_trend,
        CASE WHEN r.live_known
            THEN r.day - greatest(coalesce(r.last_order_on, r.go_live_known), r.go_live_known)
        END AS days_since_order,
        r.day - r.last_login_on AS days_since_login,
        r.longest_silence_28d,
        c.champion_login_days_prev28,
        c.champion_login_days_14d,
        coalesce(t.tickets_14d, 0) AS tickets_14d,
        coalesce(t.high_tickets_14d, 0) AS high_tickets_14d,
        coalesce(t.open_tickets, 0) AS open_tickets,
        t.oldest_open_integration_days,
        coalesce(t.billing_tickets_14d, 0) AS billing_tickets_14d,
        coalesce(t.notice_tickets_28d, 0) AS notice_tickets_28d
    FROM rolled AS r
    LEFT JOIN pit_champion AS c USING (site_id, day)
    LEFT JOIN tickets AS t USING (site_id, day)
),
group_billing AS (
    -- Sites in the same group with a billing ticket opened in the last 14 days.
    SELECT
        f.group_id,
        f.day,
        count(DISTINCT t.site_id) AS group_billing_sites_14d
    FROM (SELECT DISTINCT group_id, day FROM featured) AS f
    JOIN stg_sites AS gs ON gs.group_id = f.group_id
    JOIN stg_tickets AS t
        ON t.site_id = gs.site_id
        AND t.category = 'billing'
        AND CAST(t.opened_at AS DATE) BETWEEN f.day - 13 AND f.day
    GROUP BY f.group_id, f.day
),
group_live AS (
    SELECT group_id, day, count(*) FILTER (WHERE live_known) AS group_live_sites
    FROM featured
    GROUP BY group_id, day
),
market AS (
    -- What every live site did on the same day: the seasonal reference.
    SELECT
        day,
        median(rate_vs_expected) AS market_rate,
        median(order_trend) AS market_order_trend
    FROM featured
    GROUP BY day
)
SELECT
    f.*,
    f.rate_vs_expected / nullif(m.market_rate, 0) AS rate_vs_market,
    f.order_trend / nullif(m.market_order_trend, 0) AS order_trend_vs_market,
    coalesce(b.group_billing_sites_14d, 0) AS group_billing_sites_14d,
    g.group_live_sites
FROM featured AS f
LEFT JOIN market AS m USING (day)
LEFT JOIN group_billing AS b USING (group_id, day)
LEFT JOIN group_live AS g USING (group_id, day)
ORDER BY f.site_id, f.day;
