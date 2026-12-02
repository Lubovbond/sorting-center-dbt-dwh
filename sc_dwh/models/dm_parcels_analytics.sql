{{ config(materialized='table') }}

WITH pivoted_events AS (
    SELECT 
        parcel_id,
        MAX(CASE WHEN event_type = 'INBOUND'  THEN scan_time END) AS inbound_at,
        MAX(CASE WHEN event_type = 'SORTED'   THEN scan_time END) AS sorted_at,
        MAX(CASE WHEN event_type = 'OUTBOUND' THEN scan_time END) AS outbound_at,
        MAX(CASE WHEN event_type = 'SORTED'   THEN employee_id END) AS sorter_id
    FROM {{ source('wms_raw', 'scan_events') }}
    GROUP BY parcel_id
)

SELECT 
    p.parcel_id,
    COALESCE(p.barcode, 'NO_READ') AS barcode,
    CASE WHEN p.barcode IS NULL THEN 1 ELSE 0 END AS is_no_read,
    p.weight_kg,
    p.is_damaged,

    r_plan.destination_city AS planned_city,
    COALESCE(r_fact.destination_city, 'Не отгружена') AS actual_city,

    COALESCE(e.full_name, 'Неизвестно / Сбой ТСД') AS sorter_name,
    COALESCE(e.shift, 'Не указана') AS sorter_shift,

    pe.inbound_at,
    pe.sorted_at,
    pe.outbound_at,
    r_plan.cutoff_time AS planned_cutoff_at,

    -- В PostgreSQL разницу между timestamp переводим в минуты через EXTRACT(EPOCH FROM ...) / 60
    ROUND(EXTRACT(EPOCH FROM (pe.outbound_at - pe.inbound_at)) / 60.0, 2) AS cycle_time_min,
    ROUND(EXTRACT(EPOCH FROM (pe.sorted_at - pe.inbound_at)) / 60.0, 2) AS time_to_sort_min,

    -- Флаг засыла (Missort)
    CASE 
        WHEN p.actual_route_id IS NOT NULL AND p.target_route_id != p.actual_route_id THEN 1 
        ELSE 0 
    END AS is_missort,

    -- Флаг опоздания на рейс (Cut-off)
    CASE 
        WHEN pe.outbound_at > r_plan.cutoff_time THEN 1 
        ELSE 0 
    END AS is_late_cutoff,

    -- Флаг пропущенной сортировки
    CASE 
        WHEN pe.sorted_at IS NULL AND pe.outbound_at IS NOT NULL THEN 1 
        ELSE 0 
    END AS is_skipped_sort

FROM {{ source('wms_raw', 'parcels') }} p
LEFT JOIN pivoted_events pe              ON p.parcel_id = pe.parcel_id
LEFT JOIN {{ source('wms_raw', 'routes') }} r_plan ON p.target_route_id = r_plan.route_id
LEFT JOIN {{ source('wms_raw', 'routes') }} r_fact ON p.actual_route_id = r_fact.route_id
LEFT JOIN {{ source('wms_raw', 'employees') }} e   ON pe.sorter_id = e.employee_id
