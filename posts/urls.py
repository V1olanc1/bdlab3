from django.urls import path
from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("courses/", views.index, name="courses"),
    path("students/", views.students_list, name="students"),
    path("enrollments/", views.enrollments, name="enrollments"),
    path("olap/", views.olap_index, name="olap"),
    path("olap/query/", views.olap_query, name="olap_query"),
    path("olap/export/csv/", views.export_csv, name="export_csv"),
]