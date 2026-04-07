from urllib.parse import urlencode
import csv
import decimal

from django.db import connections
from django.http import HttpResponse
from django.shortcuts import render

CLIENTS_DB_ALIAS = "clients_db"


def fetch_all(sql, params=None, alias=CLIENTS_DB_ALIAS):
    try:
        with connections[alias].cursor() as cursor:
            cursor.execute(sql, params or [])
            columns = [col[0] for col in cursor.description] if cursor.description else []
            rows = cursor.fetchall() if cursor.description else []
        return columns, rows, None
    except Exception as exc:
        return [], [], str(exc)


def execute_sql(sql, params=None, alias=CLIENTS_DB_ALIAS):
    try:
        with connections[alias].cursor() as cursor:
            cursor.execute(sql, params or [])
        return None
    except Exception as exc:
        return str(exc)


def build_csv_response(filename, title, columns, rows):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response.write("\ufeff")

    writer = csv.writer(response, delimiter=";")
    writer.writerow([title])
    if columns:
        writer.writerow(columns)

    for row in rows:
        fixed_row = []
        for value in row:
            if isinstance(value, decimal.Decimal):
                fixed_row.append(str(value).replace(".", ","))
            else:
                fixed_row.append(value)
        writer.writerow(fixed_row)

    return response


def ensure_support_views():
    statements = [
        """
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
        """,
        """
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
        """,
    ]

    errors = []
    for statement in statements:
        error = execute_sql(statement)
        if error:
            errors.append(error)
    return errors


def get_filter_lists():
    _, city_rows, city_error = fetch_all("SELECT DISTINCT city FROM public.client ORDER BY city")
    _, rate_rows, rate_error = fetch_all("SELECT name_rate FROM public.rate ORDER BY price")
    cities = [row[0] for row in city_rows]
    rates = [row[0] for row in rate_rows]
    error = city_error or rate_error
    return cities, rates, error


def nav_context(active):
    return {
        "active_section": active,
    }


def individual_home(request):
    stats = []
    summary_queries = [
        ("Компаний", "SELECT COUNT(*) FROM public.client"),
        ("Тарифов", "SELECT COUNT(*) FROM public.rate"),
        ("Контактных лиц", "SELECT COUNT(*) FROM public.client_rate"),
    ]

    error_message = None
    for label, sql in summary_queries:
        _, rows, error = fetch_all(sql)
        if error:
            error_message = error
            stats = []
            break
        stats.append((label, rows[0][0]))

    context = {
        **nav_context("individual"),
        "stats": stats,
        "error_message": error_message,
    }
    return render(request, "individual_home.html", context)


def clients_list(request):
    sql = """
        SELECT c.company, c.city, c.name_rate, r.price
        FROM public.client c
        JOIN public.rate r ON r.name_rate = c.name_rate
        ORDER BY c.company
    """
    columns, rows, error = fetch_all(sql)
    return render(request, "individual_table.html", {
        **nav_context("clients"),
        "title": "Компании из индивидуального задания",
        "description": "Список клиентов, их городов и выбранных тарифов второй базы данных.",
        "columns": columns,
        "rows": rows,
        "error_message": error,
        "back_url": "/individual/",
        "back_label": "К разделу индивидуального задания",
    })


def rates_list(request):
    columns, rows, error = fetch_all("SELECT name_rate, price FROM public.rate ORDER BY price")
    return render(request, "individual_table.html", {
        **nav_context("rates"),
        "title": "Тарифы",
        "description": "Справочник тарифных планов и их стоимости.",
        "columns": columns,
        "rows": rows,
        "error_message": error,
        "back_url": "/individual/",
        "back_label": "К разделу индивидуального задания",
    })


def contacts_list(request):
    sql = """
        SELECT company, contact_person, telephone_number
        FROM public.client_rate
        ORDER BY company, contact_person
    """
    columns, rows, error = fetch_all(sql)
    return render(request, "individual_table.html", {
        **nav_context("contacts"),
        "title": "Контактные лица компаний",
        "description": "Таблица показывает ответственных лиц и телефоны по каждой компании.",
        "columns": columns,
        "rows": rows,
        "error_message": error,
        "back_url": "/individual/",
        "back_label": "К разделу индивидуального задания",
    })


def views_page(request):
    ensure_errors = ensure_support_views()

    data_sets = []
    view_specs = [
        (
            "Готовое представление из дампа",
            "client_company_info_view",
            "Полная сводка по компании: город, тариф, цена, контактное лицо и телефон.",
            "SELECT * FROM public.client_company_info_view ORDER BY 1, 5",
        ),
        (
            "Пользовательское представление по городам",
            "client_city_summary_view",
            "Агрегированное представление по городам с количеством компаний, контактов и средними ценами.",
            "SELECT * FROM public.client_city_summary_view",
        ),
        (
            "Пользовательское представление по тарифам",
            "rate_company_stats_view",
            "Сводка по тарифам с количеством компаний и перечнем клиентов для каждого тарифа.",
            "SELECT * FROM public.rate_company_stats_view",
        ),
    ]

    error_message = None
    for title, technical_name, description, sql in view_specs:
        columns, rows, error = fetch_all(sql)
        if error and not error_message:
            error_message = error
        data_sets.append({
            "title": title,
            "technical_name": technical_name,
            "description": description,
            "columns": columns,
            "rows": rows,
            "error": error,
        })

    if ensure_errors and not error_message:
        error_message = ensure_errors[0]

    return render(request, "individual_views.html", {
        **nav_context("views"),
        "data_sets": data_sets,
        "error_message": error_message,
    })


def analytics_home(request):
    cities, rates, error = get_filter_lists()
    analytics_options = [
        ("rollup_city_rate", "ROLL-UP по городам и тарифам"),
        ("rollup_rate", "ROLL-UP по тарифам"),
        ("cube_city_rate", "OLAP CUBE: город × тариф"),
        ("slice_city", "Срез по городу"),
        ("slice_rate", "Срез по тарифу"),
    ]

    return render(request, "individual_analytics.html", {
        **nav_context("analytics"),
        "cities": cities,
        "rates": rates,
        "analytics_options": analytics_options,
        "error_message": error,
    })


def build_analytics_result(view_key, city=None, rate_name=None):
    title = "OLAP-анализ клиентской базы"
    description = ""
    sql = None
    params = []

    if view_key == "rollup_city_rate":
        title = "ROLL-UP по городам и тарифам"
        description = "Показывает детализацию по городам и тарифам, промежуточные итоги по городам и общий итог."
        sql = """
            SELECT
                CASE WHEN GROUPING(c.city) = 1 THEN 'ИТОГО ПО ВСЕМ ГОРОДАМ' ELSE c.city END AS city,
                CASE
                    WHEN GROUPING(c.city) = 1 AND GROUPING(c.name_rate) = 1 THEN 'Все тарифы'
                    WHEN GROUPING(c.name_rate) = 1 THEN 'Промежуточный итог'
                    ELSE c.name_rate
                END AS name_rate,
                COUNT(*) AS clients_count,
                ROUND(AVG(r.price), 2) AS avg_price,
                SUM(r.price) AS total_revenue
            FROM public.client c
            JOIN public.rate r ON r.name_rate = c.name_rate
            GROUP BY ROLLUP(c.city, c.name_rate)
            ORDER BY GROUPING(c.city), c.city NULLS LAST, GROUPING(c.name_rate), c.name_rate NULLS LAST
        """
    elif view_key == "rollup_rate":
        title = "ROLL-UP по тарифам"
        description = "Агрегирует клиентскую базу по тарифным планам и добавляет итоговую строку."
        sql = """
            SELECT
                CASE WHEN GROUPING(c.name_rate) = 1 THEN 'ИТОГО' ELSE c.name_rate END AS name_rate,
                COUNT(*) AS clients_count,
                COUNT(DISTINCT c.city) AS cities_count,
                MIN(r.price) AS min_price,
                MAX(r.price) AS max_price,
                SUM(r.price) AS total_revenue
            FROM public.client c
            JOIN public.rate r ON r.name_rate = c.name_rate
            GROUP BY ROLLUP(c.name_rate)
            ORDER BY GROUPING(c.name_rate), c.name_rate NULLS LAST
        """
    elif view_key == "cube_city_rate":
        title = "OLAP CUBE: город × тариф"
        description = "Полный OLAP-куб по двум измерениям: город и тариф, включая все промежуточные агрегаты."
        sql = """
            SELECT
                CASE WHEN GROUPING(c.city) = 1 THEN 'Все города' ELSE c.city END AS city,
                CASE WHEN GROUPING(c.name_rate) = 1 THEN 'Все тарифы' ELSE c.name_rate END AS name_rate,
                COUNT(*) AS clients_count,
                ROUND(AVG(r.price), 2) AS avg_price,
                SUM(r.price) AS total_revenue
            FROM public.client c
            JOIN public.rate r ON r.name_rate = c.name_rate
            GROUP BY CUBE(c.city, c.name_rate)
            ORDER BY GROUPING(c.city), c.city NULLS LAST, GROUPING(c.name_rate), c.name_rate NULLS LAST
        """
    elif view_key == "slice_city":
        if not city:
            return title, [], [], "Для среза по городу выберите город.", ""
        title = f"Срез по городу: {city}"
        description = "Выводит компании, тарифы и контактных лиц только для выбранного города."
        sql = """
            SELECT
                c.company,
                c.city,
                c.name_rate,
                r.price,
                COALESCE(cr.contact_person, '—') AS contact_person,
                COALESCE(cr.telephone_number, '—') AS telephone_number
            FROM public.client c
            JOIN public.rate r ON r.name_rate = c.name_rate
            LEFT JOIN public.client_rate cr ON cr.company = c.company
            WHERE c.city = %s
            ORDER BY c.company, cr.contact_person NULLS LAST
        """
        params = [city]
    elif view_key == "slice_rate":
        if not rate_name:
            return title, [], [], "Для среза по тарифу выберите тариф.", ""
        title = f"Срез по тарифу: {rate_name}"
        description = "Показывает всех клиентов выбранного тарифного плана и их контактных лиц."
        sql = """
            SELECT
                c.company,
                c.city,
                c.name_rate,
                r.price,
                COALESCE(cr.contact_person, '—') AS contact_person,
                COALESCE(cr.telephone_number, '—') AS telephone_number
            FROM public.client c
            JOIN public.rate r ON r.name_rate = c.name_rate
            LEFT JOIN public.client_rate cr ON cr.company = c.company
            WHERE c.name_rate = %s
            ORDER BY c.company, cr.contact_person NULLS LAST
        """
        params = [rate_name]
    else:
        return title, [], [], "Неизвестный тип OLAP-отчёта.", ""

    columns, rows, error = fetch_all(sql, params)
    return title, columns, rows, error, description


def analytics_result(request):
    view_key = request.GET.get("view")
    city = request.GET.get("city")
    rate_name = request.GET.get("rate")

    title, columns, rows, error, description = build_analytics_result(view_key, city, rate_name)
    export_query = urlencode({
        "view": view_key or "",
        "city": city or "",
        "rate": rate_name or "",
    })

    return render(request, "individual_table.html", {
        **nav_context("analytics"),
        "title": title,
        "description": description,
        "columns": columns,
        "rows": rows,
        "error_message": error,
        "back_url": "/individual/analytics/",
        "back_label": "Назад к выбору OLAP-отчёта",
        "export_url": f"/individual/analytics/export/csv/?{export_query}",
    })


def analytics_export_csv(request):
    view_key = request.GET.get("view")
    city = request.GET.get("city")
    rate_name = request.GET.get("rate")
    title, columns, rows, error, _description = build_analytics_result(view_key, city, rate_name)
    if error:
        return HttpResponse(f"Ошибка экспорта: {error}", status=400)
    return build_csv_response("clients_olap_report.csv", title, columns, rows)


def get_complex_queries():
    return {
        "multi_contacts": {
            "title": "Компании с несколькими контактными лицами",
            "description": "JOIN + GROUP BY + HAVING + STRING_AGG: показывает компании, у которых более одного контактного лица.",
            "sql": """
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
                ORDER BY contacts_count DESC, c.company
            """,
        },
        "above_avg_rate": {
            "title": "Компании с тарифом выше средней цены",
            "description": "Запрос с подзапросом: находит клиентов, у которых цена тарифа выше среднего по всем тарифам.",
            "sql": """
                SELECT
                    c.company,
                    c.city,
                    c.name_rate,
                    r.price
                FROM public.client c
                JOIN public.rate r ON r.name_rate = c.name_rate
                WHERE r.price > (SELECT AVG(price) FROM public.rate)
                ORDER BY r.price DESC, c.company
            """,
        },
        "city_revenue": {
            "title": "Выручка по городам",
            "description": "Сложная агрегация с LEFT JOIN: считает компании, контакты и суммарную выручку по каждому городу.",
            "sql": """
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
                ORDER BY total_revenue DESC, c.city
            """,
        },
    }


def complex_queries_home(request):
    queries = get_complex_queries()
    return render(request, "individual_queries.html", {
        **nav_context("queries"),
        "queries": queries,
    })


def build_complex_query_result(query_key):
    queries = get_complex_queries()
    query_info = queries.get(query_key)
    if not query_info:
        return "Сложные SQL-запросы", "", [], [], "Неизвестный запрос."

    columns, rows, error = fetch_all(query_info["sql"])
    return query_info["title"], query_info["description"], columns, rows, error


def complex_query_result(request):
    query_key = request.GET.get("query")
    title, description, columns, rows, error = build_complex_query_result(query_key)
    export_query = urlencode({
        "query": query_key or "",
    })

    return render(request, "individual_table.html", {
        **nav_context("queries"),
        "title": title,
        "description": description,
        "columns": columns,
        "rows": rows,
        "error_message": error,
        "back_url": "/individual/queries/",
        "back_label": "Назад к списку сложных запросов",
        "export_url": f"/individual/queries/export/csv/?{export_query}",
    })


def complex_query_export_csv(request):
    query_key = request.GET.get("query")
    title, _description, columns, rows, error = build_complex_query_result(query_key)
    if error:
        return HttpResponse(f"Ошибка экспорта: {error}", status=400)
    return build_csv_response("clients_complex_query.csv", title, columns, rows)
