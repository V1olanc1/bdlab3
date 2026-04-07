-- 1. Компании с несколькими контактными лицами
SELECT
    c.company,
    c.city,
    c.name_rate,
    COUNT(cr.contact_person) AS contacts_count,
    STRING_AGG(cr.contact_person, ', ' ORDER BY cr.contact_person) AS contacts
FROM public.client c
JOIN public.client_rate cr ON cr.company = c.company
GROUP BY c.company, c.city, c.name_rate
HAVING COUNT(cr.contact_person) > 1
ORDER BY contacts_count DESC, c.company;

-- 2. Компании с тарифом выше средней цены
SELECT
    c.company,
    c.city,
    c.name_rate,
    r.price
FROM public.client c
JOIN public.rate r ON r.name_rate = c.name_rate
WHERE r.price > (SELECT AVG(price) FROM public.rate)
ORDER BY r.price DESC, c.company;

-- 3. Выручка по городам
SELECT
    c.city,
    COUNT(DISTINCT c.company) AS clients_count,
    COUNT(cr.contact_person) AS contacts_count,
    SUM(r.price) AS total_revenue,
    ROUND(AVG(r.price), 2) AS avg_price
FROM public.client c
JOIN public.rate r ON r.name_rate = c.name_rate
LEFT JOIN public.client_rate cr ON cr.company = c.company
GROUP BY c.city
ORDER BY total_revenue DESC, c.city;


