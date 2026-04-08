from urllib.parse import urlencode
import csv
import decimal

from django.db import connections
from django.db.models import Avg, Count, Max, Min, Prefetch, Sum
from django.http import HttpResponse
from django.shortcuts import render

from .models import (
    Client,
    ClientCompanyInfoView,
    ClientCitySummaryView,
    ClientRate,
    Rate,
    RateCompanyStatsView,
)

CLIENTS_DB_ALIAS = "clients_db"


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


def nav_context(active):
    return {"active_section": active}


def safe_eval(builder):
    try:
        return builder(), None
    except Exception as exc:
        return None, str(exc)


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
        ORDER BY r.price, r.name_rate;
        """,
    ]

    try:
        with connections[CLIENTS_DB_ALIAS].cursor() as cursor:
            for statement in statements:
                cursor.execute(statement)
        return None
    except Exception as exc:
        return str(exc)


def get_filter_lists():
    def builder():
        cities = list(
            Client.objects.using(CLIENTS_DB_ALIAS)
            .order_by("city")
            .values_list("city", flat=True)
            .distinct()
        )
        rates = list(
            Rate.objects.using(CLIENTS_DB_ALIAS)
            .order_by("price", "name_rate")
            .values_list("name_rate", flat=True)
        )
        return cities, rates

    data, error = safe_eval(builder)
    if error:
        return [], [], error
    return data[0], data[1], None


def individual_home(request):
    def builder():
        return [
            ("Компаний", Client.objects.using(CLIENTS_DB_ALIAS).count()),
            ("Тарифов", Rate.objects.using(CLIENTS_DB_ALIAS).count()),
            ("Контактных лиц", ClientRate.objects.using(CLIENTS_DB_ALIAS).count()),
        ]

    stats, error = safe_eval(builder)
    return render(
        request,
        "individual_home.html",
        {
            **nav_context("individual"),
            "stats": stats or [],
            "error_message": error,
        },
    )


def clients_list(request):
    def builder():
        queryset = (
            Client.objects.using(CLIENTS_DB_ALIAS)
            .select_related("rate")
            .order_by("company")
        )
        rows = [[obj.company, obj.city, obj.rate.name_rate, obj.rate.price] for obj in queryset]
        return ["Компания", "Город", "Тариф", "Цена"], rows

    data, error = safe_eval(builder)
    columns, rows = data if data else ([], [])
    return render(
        request,
        "individual_table.html",
        {
            **nav_context("clients"),
            "title": "Компании из индивидуального задания",
            "description": "Список клиентов, их городов и подключённых тарифов, полученный через ORM Django.",
            "columns": columns,
            "rows": rows,
            "error_message": error,
            "back_url": "/individual/",
            "back_label": "К разделу индивидуального задания",
        },
    )


def rates_list(request):
    def builder():
        queryset = Rate.objects.using(CLIENTS_DB_ALIAS).order_by("price", "name_rate")
        rows = [[obj.name_rate, obj.price] for obj in queryset]
        return ["Тариф", "Цена"], rows

    data, error = safe_eval(builder)
    columns, rows = data if data else ([], [])
    return render(
        request,
        "individual_table.html",
        {
            **nav_context("rates"),
            "title": "Тарифы",
            "description": "Справочник тарифных планов и их стоимости через ORM-модель Rate.",
            "columns": columns,
            "rows": rows,
            "error_message": error,
            "back_url": "/individual/",
            "back_label": "К разделу индивидуального задания",
        },
    )


def contacts_list(request):
    def builder():
        queryset = (
            ClientRate.objects.using(CLIENTS_DB_ALIAS)
            .select_related("company")
            .order_by("company__company", "contact_person")
        )
        rows = [[obj.company.company, obj.contact_person, obj.telephone_number] for obj in queryset]
        return ["Компания", "Контактное лицо", "Телефон"], rows

    data, error = safe_eval(builder)
    columns, rows = data if data else ([], [])
    return render(
        request,
        "individual_table.html",
        {
            **nav_context("contacts"),
            "title": "Контактные лица компаний",
            "description": "Таблица контактных лиц и телефонов, полученная через ORM-связь ClientRate → Client.",
            "columns": columns,
            "rows": rows,
            "error_message": error,
            "back_url": "/individual/",
            "back_label": "К разделу индивидуального задания",
        },
    )


def views_page(request):
    ddl_error = ensure_support_views()

    def builder():
        data_sets = []
        data_sets.append(
            {
                "title": "Готовое представление из дампа",
                "technical_name": "client_company_info_view",
                "description": "Полная сводка по компании: город, тариф, цена, контактное лицо и телефон. Данные читаются через unmanaged ORM-модель представления.",
                "columns": ["Компания", "Город", "Тариф", "Цена", "Контактное лицо", "Телефон"],
                "rows": list(
                    ClientCompanyInfoView.objects.using(CLIENTS_DB_ALIAS)
                    .order_by("company", "contact_person")
                    .values_list("company", "city", "tariff", "price", "contact_person", "phone")
                ),
                "error": None,
            }
        )
        data_sets.append(
            {
                "title": "Пользовательское представление по городам",
                "technical_name": "client_city_summary_view",
                "description": "Агрегированная сводка по городам с количеством компаний, контактов и средними ценами.",
                "columns": ["Город", "Компаний", "Контактов", "Мин. цена", "Макс. цена", "Средняя цена"],
                "rows": list(
                    ClientCitySummaryView.objects.using(CLIENTS_DB_ALIAS)
                    .order_by("city")
                    .values_list("city", "clients_count", "contacts_count", "min_price", "max_price", "avg_price")
                ),
                "error": None,
            }
        )
        data_sets.append(
            {
                "title": "Пользовательское представление по тарифам",
                "technical_name": "rate_company_stats_view",
                "description": "Сводка по тарифам с количеством компаний и перечислением клиентов для каждого тарифа.",
                "columns": ["Тариф", "Цена", "Компаний", "Список компаний"],
                "rows": list(
                    RateCompanyStatsView.objects.using(CLIENTS_DB_ALIAS)
                    .order_by("price", "name_rate")
                    .values_list("name_rate", "price", "clients_count", "companies")
                ),
                "error": None,
            }
        )
        return data_sets

    data_sets, query_error = safe_eval(builder)
    error_message = ddl_error or query_error

    return render(
        request,
        "individual_views.html",
        {
            **nav_context("views"),
            "data_sets": data_sets or [],
            "error_message": error_message,
        },
    )


def analytics_home(request):
    cities, rates, error = get_filter_lists()
    analytics_options = [
        ("rollup_city_rate", "Roll-up по городам и тарифам"),
        ("rollup_rate", "Roll-up по тарифам"),
        ("cube_city_rate", "Плоское представление «Город × тариф»"),
        ("slice_city", "Срез по городу"),
        ("slice_rate", "Срез по тарифу"),
    ]

    return render(
        request,
        "individual_analytics.html",
        {
            **nav_context("analytics"),
            "cities": cities,
            "rates": rates,
            "analytics_options": analytics_options,
            "error_message": error,
        },
    )


def _format_contact_rows(queryset):
    rows = []
    for client in queryset:
        contacts = list(client.contacts.all())
        if contacts:
            for contact in contacts:
                rows.append(
                    [
                        client.company,
                        client.city,
                        client.rate.name_rate,
                        client.rate.price,
                        contact.contact_person,
                        contact.telephone_number,
                    ]
                )
        else:
            rows.append([client.company, client.city, client.rate.name_rate, client.rate.price, "—", "—"])
    return rows


def build_analytics_result(view_key, city=None, rate_name=None):
    title = "OLAP-анализ клиентской базы"
    description = ""

    def rollup_city_rate_builder():
        detail_qs = list(
            Client.objects.using(CLIENTS_DB_ALIAS)
            .values("city", "rate__name_rate")
            .annotate(
                clients_count=Count("company"),
                avg_price=Avg("rate__price"),
                total_revenue=Sum("rate__price"),
            )
            .order_by("city", "rate__name_rate")
        )
        city_totals = {
            item["city"]: item
            for item in Client.objects.using(CLIENTS_DB_ALIAS)
            .values("city")
            .annotate(
                clients_count=Count("company"),
                avg_price=Avg("rate__price"),
                total_revenue=Sum("rate__price"),
            )
        }
        grand_total = Client.objects.using(CLIENTS_DB_ALIAS).aggregate(
            clients_count=Count("company"),
            avg_price=Avg("rate__price"),
            total_revenue=Sum("rate__price"),
        )

        rows = []
        current_city = None
        for item in detail_qs:
            if current_city is not None and item["city"] != current_city:
                subtotal = city_totals[current_city]
                rows.append(
                    [
                        current_city,
                        "Промежуточный итог",
                        subtotal["clients_count"],
                        subtotal["avg_price"],
                        subtotal["total_revenue"],
                    ]
                )
            rows.append(
                [
                    item["city"],
                    item["rate__name_rate"],
                    item["clients_count"],
                    item["avg_price"],
                    item["total_revenue"],
                ]
            )
            current_city = item["city"]

        if current_city is not None:
            subtotal = city_totals[current_city]
            rows.append(
                [
                    current_city,
                    "Промежуточный итог",
                    subtotal["clients_count"],
                    subtotal["avg_price"],
                    subtotal["total_revenue"],
                ]
            )

        rows.append(
            [
                "ИТОГО ПО ВСЕМ ГОРОДАМ",
                "Все тарифы",
                grand_total["clients_count"],
                grand_total["avg_price"],
                grand_total["total_revenue"],
            ]
        )
        return rows

    def rollup_rate_builder():
        detail_qs = list(
            Client.objects.using(CLIENTS_DB_ALIAS)
            .values("rate__name_rate")
            .annotate(
                clients_count=Count("company"),
                cities_count=Count("city", distinct=True),
                min_price=Min("rate__price"),
                max_price=Max("rate__price"),
                total_revenue=Sum("rate__price"),
            )
            .order_by("rate__name_rate")
        )
        grand_total = Client.objects.using(CLIENTS_DB_ALIAS).aggregate(
            clients_count=Count("company"),
            cities_count=Count("city", distinct=True),
            min_price=Min("rate__price"),
            max_price=Max("rate__price"),
            total_revenue=Sum("rate__price"),
        )
        rows = [
            [
                item["rate__name_rate"],
                item["clients_count"],
                item["cities_count"],
                item["min_price"],
                item["max_price"],
                item["total_revenue"],
            ]
            for item in detail_qs
        ]
        rows.append(
            [
                "ИТОГО",
                grand_total["clients_count"],
                grand_total["cities_count"],
                grand_total["min_price"],
                grand_total["max_price"],
                grand_total["total_revenue"],
            ]
        )
        return rows

    def cube_builder():
        queryset = (
            Client.objects.using(CLIENTS_DB_ALIAS)
            .select_related("rate")
            .annotate(contacts_count=Count("contacts"))
            .order_by("city", "rate__name_rate", "company")
        )
        return [
            [obj.city, obj.rate.name_rate, obj.company, obj.rate.price, obj.contacts_count]
            for obj in queryset
        ]

    def slice_city_builder():
        if not city:
            raise ValueError("Для среза по городу выберите город.")
        queryset = (
            Client.objects.using(CLIENTS_DB_ALIAS)
            .select_related("rate")
            .prefetch_related(
                Prefetch(
                    "contacts",
                    queryset=ClientRate.objects.using(CLIENTS_DB_ALIAS).order_by("contact_person"),
                )
            )
            .filter(city=city)
            .order_by("company")
        )
        return _format_contact_rows(queryset)

    def slice_rate_builder():
        if not rate_name:
            raise ValueError("Для среза по тарифу выберите тариф.")
        queryset = (
            Client.objects.using(CLIENTS_DB_ALIAS)
            .select_related("rate")
            .prefetch_related(
                Prefetch(
                    "contacts",
                    queryset=ClientRate.objects.using(CLIENTS_DB_ALIAS).order_by("contact_person"),
                )
            )
            .filter(rate_id=rate_name)
            .order_by("company")
        )
        return _format_contact_rows(queryset)

    try:
        if view_key == "rollup_city_rate":
            title = "OLAP: Roll-up по городам и тарифам"
            description = "Отчёт построен через ORM: детальные строки по парам «город + тариф», затем добавлены промежуточные итоги по каждому городу и общий итог по всей базе."
            columns = ["Город", "Тариф", "Компаний", "Средняя цена", "Суммарная стоимость"]
            rows = rollup_city_rate_builder()
        elif view_key == "rollup_rate":
            title = "OLAP: Roll-up по тарифам"
            description = "Сводная таблица по тарифным планам с количеством компаний, числом городов и итоговой стоимостью. Итоговая строка добавляется программно, как и в первой части проекта."
            columns = ["Тариф", "Компаний", "Городов", "Мин. цена", "Макс. цена", "Суммарная стоимость"]
            rows = rollup_rate_builder()
        elif view_key == "cube_city_rate":
            title = "OLAP: Плоское представление «Город × тариф»"
            description = "Плоское представление двумерного куба по измерениям «город» и «тариф», аналогично первой части лабораторной работы."
            columns = ["Город", "Тариф", "Компания", "Цена", "Контактов"]
            rows = cube_builder()
        elif view_key == "slice_city":
            title = f"OLAP: Срез по городу — {city}"
            description = "Детальная выборка компаний, тарифов и контактов для одного выбранного города через ORM-фильтрацию."
            columns = ["Компания", "Город", "Тариф", "Цена", "Контактное лицо", "Телефон"]
            rows = slice_city_builder()
        elif view_key == "slice_rate":
            title = f"OLAP: Срез по тарифу — {rate_name}"
            description = "Детальная выборка всех клиентов выбранного тарифа и связанных контактных лиц."
            columns = ["Компания", "Город", "Тариф", "Цена", "Контактное лицо", "Телефон"]
            rows = slice_rate_builder()
        else:
            return title, [], [], "Неизвестный тип OLAP-отчёта.", ""
    except Exception as exc:
        return title, [], [], str(exc), ""

    return title, columns, rows, None, description


def analytics_result(request):
    view_key = request.GET.get("view")
    city = request.GET.get("city")
    rate_name = request.GET.get("rate")

    title, columns, rows, error, description = build_analytics_result(view_key, city, rate_name)
    export_query = urlencode({"view": view_key or "", "city": city or "", "rate": rate_name or ""})

    return render(
        request,
        "individual_table.html",
        {
            **nav_context("analytics"),
            "title": title,
            "description": description,
            "columns": columns,
            "rows": rows,
            "error_message": error,
            "back_url": "/individual/analytics/",
            "back_label": "Назад к выбору OLAP-отчёта",
            "export_url": f"/individual/analytics/export/csv/?{export_query}",
        },
    )


def analytics_export_csv(request):
    view_key = request.GET.get("view")
    city = request.GET.get("city")
    rate_name = request.GET.get("rate")
    title, columns, rows, error, _description = build_analytics_result(view_key, city, rate_name)
    if error:
        return HttpResponse(f"Ошибка экспорта: {error}", status=400)
    return build_csv_response("clients_olap_report.csv", title, columns, rows)
