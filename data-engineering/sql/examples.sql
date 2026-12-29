-- Five questions the PostgreSQL tables can answer. Money is stored in paise, so divide by 100.
-- Run them all:  docker compose exec postgres psql -U app -d analytics -f /sql/examples.sql

-- 1. Which restaurants earn the most, and how often do their orders fail?
SELECT r.name,
       count(*)                                                                AS orders,
       round(coalesce(sum(o.total_amount_minor) FILTER (WHERE o.status = 'DELIVERED'), 0)
             / 100.0, 2)                                                       AS revenue_rupees,
       round(100.0 * count(*) FILTER (WHERE o.status IN ('CANCELLED', 'REJECTED'))
             / count(*), 1)                                                    AS failed_percent
FROM fact_orders o
JOIN dim_restaurants r USING (restaurant_id)
GROUP BY r.restaurant_id, r.name
ORDER BY revenue_rupees DESC
LIMIT 10;

-- 2. When are the busy hours (India time)?
SELECT order_hour_ist                                        AS hour,
       count(*)                                              AS orders,
       round(avg(delivery_minutes)::numeric, 1)              AS avg_delivery_minutes,
       repeat('#', (count(*) * 40 / max(count(*)) OVER ())::int) AS chart
FROM fact_orders
GROUP BY order_hour_ist
ORDER BY order_hour_ist;

-- 3. Where does the time go between ordering and eating? (median minutes per step)
SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM accepted_at - created_at) / 60)
           AS waiting_for_restaurant,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY prep_minutes) AS cooking,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM picked_up_at - ready_at) / 60)
           AS waiting_for_pickup,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM delivered_at - picked_up_at) / 60)
           AS driving
FROM fact_orders
WHERE status = 'DELIVERED';

-- 4. Best-selling dish of each restaurant (window function).
SELECT restaurant, dish, units
FROM (
    SELECT r.name AS restaurant, i.item_name AS dish, sum(i.quantity) AS units,
           row_number() OVER (PARTITION BY r.restaurant_id
                              ORDER BY sum(i.quantity) DESC, i.item_name) AS place
    FROM fact_order_items i
    JOIN fact_orders o USING (order_id)
    JOIN dim_restaurants r ON r.restaurant_id = i.restaurant_id
    WHERE o.status = 'DELIVERED'
    GROUP BY r.restaurant_id, r.name, i.item_name
) ranked
WHERE place = 1
ORDER BY units DESC, restaurant;

-- 5. Do slow deliveries get worse reviews?
SELECT CASE WHEN o.delivery_minutes < 40 THEN '1. under 40 min'
            WHEN o.delivery_minutes < 60 THEN '2. 40 to 60 min'
            ELSE '3. over 60 min' END         AS delivery_time,
       count(*)                               AS reviews,
       round(avg(v.rating), 2)                AS avg_rating
FROM fact_reviews v
JOIN fact_orders o USING (order_id)
WHERE o.delivery_minutes IS NOT NULL
GROUP BY 1
ORDER BY 1;
