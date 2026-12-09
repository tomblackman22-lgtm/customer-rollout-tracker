-- One row per site: contract date, go-live date and where the go-live date came from.
--
-- Go-live date: the recorded go-live milestone. If no go-live was recorded but the site has
-- placed orders, the first order date stands in and the source is 'inferred'. A site with
-- neither is not live.
-- Contract date: the site's own contract milestone, or its group's contract date if the
-- site has none.
CREATE OR REPLACE TABLE site_status AS
WITH m AS (
    SELECT
        site_id,
        max(occurred_on) FILTER (WHERE milestone = 'contract_signed') AS contract_milestone,
        max(occurred_on) FILTER (WHERE milestone = 'go_live') AS go_live_recorded,
        max(occurred_on) AS last_milestone_on
    FROM stg_milestones
    GROUP BY site_id
),
first_order AS (
    SELECT site_id, min(day) AS first_order_on
    FROM stg_orders
    GROUP BY site_id
)
SELECT
    s.site_id,
    s.group_id,
    s.owner_id,
    s.size_band,
    s.expected_weekly_orders,
    s.planned_go_live,
    coalesce(m.contract_milestone, s.group_contract_signed) AS contract_signed,
    coalesce(m.go_live_recorded, f.first_order_on) AS go_live,
    CASE
        WHEN m.go_live_recorded IS NOT NULL THEN 'recorded'
        WHEN f.first_order_on IS NOT NULL THEN 'inferred'
    END AS go_live_source,
    m.last_milestone_on,
    f.first_order_on
FROM stg_sites AS s
LEFT JOIN m USING (site_id)
LEFT JOIN first_order AS f USING (site_id);
