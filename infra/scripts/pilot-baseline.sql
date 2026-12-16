-- Pilot baseline (S6-07): every gate in docs/01-product-requirements.md §4 that can be measured
-- today, by plain SQL against a READ REPLICA or a restored backup. Run as rekebo_admin:
--   psql "$ADMIN_DATABASE_URL" -v since="'2027-03-01'" -f infra/scripts/pilot-baseline.sql
-- Nothing here is personal data: counts, medians and rates only.

\echo '== weekly active shops (sent a quote or moved a ticket) =='
SELECT date_trunc('week', at) AS week, count(DISTINCT business_id) AS active_shops
FROM (
  SELECT business_id, sent_at AS at FROM quotes WHERE sent_at >= :since
  UNION ALL
  SELECT business_id, created_at FROM ticket_events WHERE created_at >= :since AND actor_kind = 'shop'
) a GROUP BY 1 ORDER BY 1;

\echo '== quotes per matched request =='
SELECT count(*) AS requests,
       round(avg(n), 2) AS avg_quotes,
       count(*) FILTER (WHERE n >= 3) AS with_three_or_more
FROM (
  SELECT r.id, count(q.id) FILTER (WHERE q.sent_at IS NOT NULL) AS n
  FROM requests r LEFT JOIN quotes q ON q.request_id = r.id
  WHERE r.created_at >= :since AND r.status IN ('matched', 'approved')
  GROUP BY r.id
) t;

\echo '== time to first quote (minutes) =='
SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY m) AS median_min,
       percentile_cont(0.9) WITHIN GROUP (ORDER BY m) AS p90_min
FROM (
  SELECT extract(epoch FROM min(q.sent_at) - r.created_at) / 60 AS m
  FROM requests r JOIN quotes q ON q.request_id = r.id AND q.sent_at IS NOT NULL
  WHERE r.created_at >= :since GROUP BY r.id, r.created_at
) t;

\echo '== quote acceptance rate =='
SELECT count(*) FILTER (WHERE status = 'approved') AS approved,
       count(*) FILTER (WHERE status IN ('approved', 'declined')) AS decided,
       round(count(*) FILTER (WHERE status = 'approved')::numeric
             / NULLIF(count(*) FILTER (WHERE status IN ('approved', 'declined')), 0), 3) AS rate
FROM quotes WHERE sent_at >= :since;

\echo '== repairs: outcome, evidence coverage, time to ready =='
SELECT count(*) AS tickets,
       count(*) FILTER (WHERE status = 'collected' AND collection_basis = 'customer') AS confirmed_by_customer,
       count(*) FILTER (WHERE status = 'collected' AND collection_basis = 'auto') AS auto_closed,
       count(*) FILTER (WHERE status = 'cancelled') AS cancelled,
       round(count(*) FILTER (WHERE EXISTS (
         SELECT 1 FROM ticket_media m WHERE m.ticket_id = t.id AND m.removed_at IS NULL))::numeric
         / NULLIF(count(*), 0), 3) AS evidence_coverage,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM ready_at - approved_at) / 3600)
         AS median_hours_to_ready,
       round(count(*) FILTER (WHERE ready_at <= promised_ready_at)::numeric
             / NULLIF(count(*) FILTER (WHERE ready_at IS NOT NULL), 0), 3) AS on_time_rate
FROM tickets t WHERE approved_at >= :since;

\echo '== reviews and disputes =='
SELECT (SELECT count(*) FROM reviews WHERE created_at >= :since) AS reviews,
       (SELECT round(avg(rating), 2) FROM reviews WHERE created_at >= :since AND status = 'published') AS avg_rating,
       (SELECT count(*) FROM reports WHERE created_at >= :since) AS reports,
       (SELECT count(*) FROM tickets WHERE approved_at >= :since) AS tickets,
       round((SELECT count(*) FROM reports WHERE created_at >= :since)::numeric
             / NULLIF((SELECT count(*) FROM tickets WHERE approved_at >= :since), 0), 3) AS reports_per_ticket;

\echo '== 90-day owner retention (shops created >= 90 days ago still active in the last 30 days) =='
SELECT count(*) AS shops_90d_old,
       count(*) FILTER (WHERE EXISTS (
         SELECT 1 FROM ticket_events e WHERE e.business_id = b.id AND e.created_at > now() - interval '30 days'
         UNION ALL
         SELECT 1 FROM quotes q WHERE q.business_id = b.id AND q.sent_at > now() - interval '30 days'
       )) AS still_active
FROM businesses b WHERE b.created_at <= now() - interval '90 days' AND b.status = 'active';
