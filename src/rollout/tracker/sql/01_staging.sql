-- Staging: tidy copies of the raw tables, as known on the as-of date.
-- Only records that existed by the as-of date are kept, so the models never see the future.
-- Duplicates are removed here, once, so every later model can trust these tables.

-- Sites with their group's contract date, used when a site has no contract milestone.
CREATE OR REPLACE TABLE stg_sites AS
SELECT
    s.site_id,
    s.group_id,
    s.owner_id,
    s.size_band,
    s.expected_weekly_orders,
    s.planned_go_live,
    g.contract_signed AS group_contract_signed
FROM raw_sites AS s
LEFT JOIN raw_groups AS g USING (group_id);

-- One row per site and milestone. A milestone counts once it has been recorded, and a
-- duplicate record of the same milestone is ignored (the earliest date is kept).
CREATE OR REPLACE TABLE stg_milestones AS
SELECT
    site_id,
    milestone,
    min(occurred_on) AS occurred_on,
    min(recorded_at) AS first_recorded_at,
    count(*) AS records
FROM raw_milestones
WHERE CAST(recorded_at AS DATE) <= getvariable('as_of')
GROUP BY site_id, milestone;

-- Orders, one row per order. A duplicate record shares its order_id with the original.
CREATE OR REPLACE TABLE stg_orders AS
SELECT
    order_id,
    any_value(site_id) AS site_id,
    any_value(user_id) AS user_id,
    min(placed_at) AS placed_at,
    CAST(min(placed_at) AS DATE) AS day,
    any_value(lines) AS lines
FROM raw_orders
WHERE CAST(placed_at AS DATE) <= getvariable('as_of')
GROUP BY order_id;

-- Logins, one row per user, site and day.
CREATE OR REPLACE TABLE stg_logins AS
SELECT DISTINCT site_id, user_id, day
FROM raw_logins
WHERE day <= getvariable('as_of');

CREATE OR REPLACE TABLE stg_users AS
SELECT user_id, site_id, invited_on, role
FROM raw_users
WHERE invited_on <= getvariable('as_of');

-- Tickets opened by the as-of date. A ticket closed after the as-of date is still open then.
CREATE OR REPLACE TABLE stg_tickets AS
SELECT
    ticket_id,
    site_id,
    opened_at,
    CASE WHEN CAST(closed_at AS DATE) <= getvariable('as_of') THEN closed_at END AS closed_at,
    category,
    severity
FROM raw_tickets
WHERE CAST(opened_at AS DATE) <= getvariable('as_of');
