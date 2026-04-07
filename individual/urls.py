from django.urls import path
from . import views

urlpatterns = [
    path("", views.individual_home, name="individual_home"),
    path("clients/", views.clients_list, name="individual_clients"),
    path("rates/", views.rates_list, name="individual_rates"),
    path("contacts/", views.contacts_list, name="individual_contacts"),
    path("views/", views.views_page, name="individual_views"),
    path("analytics/", views.analytics_home, name="individual_analytics"),
    path("analytics/result/", views.analytics_result, name="individual_analytics_result"),
    path("analytics/export/csv/", views.analytics_export_csv, name="individual_analytics_export_csv"),
    path("queries/", views.complex_queries_home, name="individual_queries"),
    path("queries/result/", views.complex_query_result, name="individual_query_result"),
    path("queries/export/csv/", views.complex_query_export_csv, name="individual_query_export_csv"),
]
