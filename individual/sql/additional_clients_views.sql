CREATE OR REPLACE VIEW public.client_city_summary_view AS
SELECT
    c.city,
    COUNT(DISTINCT c.company) AS clients_count,
    COUNT(cr.contact_person) AS contacts_count,
    MIN(r.price) AS min_price,
    MAX(r.price) AS max_price,
    ROUND(AVG(r.price), 2) AS avg_price
FROM public.client c
JOIN public.rate r ON r.name_rate = c.name_rate
LEFT JOIN public.client_rate cr ON cr.company = c.company
GROUP BY c.city
ORDER BY c.city;

CREATE OR REPLACE VIEW public.rate_company_stats_view AS
SELECT
    r.name_rate,
    r.price,
    COUNT(c.company) AS clients_count,
    STRING_AGG(c.company, ', ' ORDER BY c.company) AS companies
FROM public.rate r
LEFT JOIN public.client c ON c.name_rate = r.name_rate
GROUP BY r.name_rate, r.price
ORDER BY r.price;
