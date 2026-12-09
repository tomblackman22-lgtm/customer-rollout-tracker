-- One row per site with every per-site metric, as of the as-of date.
CREATE OR REPLACE TABLE site_metrics AS
WITH activation AS (
    SELECT site_id, min(day) AS activation_date
    FROM site_days
    WHERE is_live AND live_users_7d >= 3 AND live_orders_7d >= 1
    GROUP BY site_id
),
first_live_order AS (
    SELECT o.site_id, min(o.day) AS first_order_on
    FROM stg_orders AS o
    JOIN site_status AS s USING (site_id)
    WHERE o.day >= s.go_live
    GROUP BY o.site_id
),
today AS (
    SELECT site_id, order_rate_vs_expected
    FROM site_days
    WHERE day = getvariable('as_of')
)
SELECT
    s.site_id,
    s.group_id,
    s.owner_id,
    s.size_band,
    s.contract_signed,
    s.go_live,
    s.go_live_source,
    s.go_live IS NOT NULL AND s.go_live <= getvariable('as_of') AS is_live,
    -- Days to go-live: only for a recorded go-live.
    CASE WHEN s.go_live_source = 'recorded' THEN s.go_live - s.contract_signed
    END AS days_to_go_live,
    a.activation_date,
    -- Time to first order: only for a recorded go-live; never zero for "no order yet".
    CASE WHEN s.go_live_source = 'recorded' THEN f.first_order_on - s.go_live
    END AS days_to_first_order,
    CASE
        WHEN s.go_live IS NULL THEN 'not live'
        WHEN s.go_live_source = 'inferred' THEN 'go-live not recorded'
        WHEN f.first_order_on IS NULL THEN 'not yet'
        ELSE 'ordered'
    END AS first_order_status,
    t.order_rate_vs_expected
FROM site_status AS s
LEFT JOIN activation AS a USING (site_id)
LEFT JOIN first_live_order AS f USING (site_id)
LEFT JOIN today AS t USING (site_id)
ORDER BY s.site_id;
