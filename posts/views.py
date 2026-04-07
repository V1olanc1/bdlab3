from django.shortcuts import render
from django.db.models import Count, Avg, Min, Max
from django.db.models.functions import ExtractYear
from django.http import HttpResponse
from urllib.parse import urlencode
import csv
import decimal

from .models import Course, Student, StudentCourse


def home(request):
    return render(request, "home.html")


def index(request):
    courses = Course.objects.all().order_by("course_name")
    return render(request, "courses.html", {"courses": courses})


def students_list(request):
    students = Student.objects.all().order_by("last_name")
    return render(request, "students.html", {"students": students})


def enrollments(request):
    enrollments = StudentCourse.objects.select_related("student", "course").all()
    return render(request, "enrollments.html", {"enrollments": enrollments})


def olap_index(request):
    courses = Course.objects.all().order_by("course_name")
    students = Student.objects.all().order_by("last_name", "first_name")
    return render(request, "olap.html", {
        "courses": courses,
        "students": students
    })


def build_olap_data(view, course_id=None, student_id=None):
    columns = []
    rows = []
    title = "OLAP"

    if view == "rollup_course":
        title = "OLAP: Roll-up по курсу"
        qs = StudentCourse.objects.select_related("course").values("course__course_name").annotate(
            records_count=Count("id"),
            avg_grade=Avg("grade"),
            min_grade=Min("grade"),
            max_grade=Max("grade")
        ).order_by("course__course_name")

        columns = ["Курс", "Записей", "Средний балл", "Мин", "Макс"]
        rows = [
            [r["course__course_name"], r["records_count"], r["avg_grade"], r["min_grade"], r["max_grade"]]
            for r in qs
        ]

    elif view == "rollup_student":
        title = "OLAP: Roll-up по студенту"
        qs = StudentCourse.objects.select_related("student").values(
            "student__first_name", "student__last_name"
        ).annotate(
            courses_count=Count("id"),
            avg_grade=Avg("grade"),
            min_grade=Min("grade"),
            max_grade=Max("grade")
        ).order_by("student__last_name", "student__first_name")

        columns = ["Студент", "Курсов", "Средний балл", "Мин", "Макс"]
        rows = [
            [
                f'{r["student__first_name"]} {r["student__last_name"]}',
                r["courses_count"],
                r["avg_grade"],
                r["min_grade"],
                r["max_grade"]
            ]
            for r in qs
        ]

    elif view == "rollup_year":
        title = "OLAP: Roll-up по году"
        qs = StudentCourse.objects.annotate(
            year=ExtractYear("enrollment_date")
        ).values("year").annotate(
            records_count=Count("id"),
            avg_grade=Avg("grade")
        ).order_by("year")

        columns = ["Год", "Записей", "Средний балл"]
        rows = [[r["year"], r["records_count"], r["avg_grade"]] for r in qs]

    elif view == "slice_course" and course_id:
        title = "OLAP: Срез по курсу"
        qs = StudentCourse.objects.select_related("student", "course").filter(
            course_id=course_id
        ).order_by("-grade")

        columns = ["Студент", "Оценка", "Дата записи"]
        rows = [
            [f"{r.student.first_name} {r.student.last_name}", r.grade, r.enrollment_date]
            for r in qs
        ]

    elif view == "slice_student" and student_id:
        title = "OLAP: Срез по студенту"
        qs = StudentCourse.objects.select_related("student", "course").filter(
            student_id=student_id
        ).order_by("course__course_name")

        columns = ["Курс", "Оценка", "Дата записи"]
        rows = [[r.course.course_name, r.grade, r.enrollment_date] for r in qs]

    elif view == "cube_course_student":
        title = "OLAP: Курс × Студент"
        qs = StudentCourse.objects.select_related("student", "course").order_by(
            "course__course_name", "student__last_name"
        )

        columns = ["Курс", "Студент", "Оценка", "Дата"]
        rows = [
            [r.course.course_name, f"{r.student.first_name} {r.student.last_name}", r.grade, r.enrollment_date]
            for r in qs
        ]

    return title, columns, rows


def olap_query(request):
    view = request.GET.get("view")
    course_id = request.GET.get("courseId")
    student_id = request.GET.get("studentId")

    title, columns, rows = build_olap_data(view, course_id, student_id)

    export_query = urlencode({
        "view": view or "",
        "courseId": course_id or "",
        "studentId": student_id or ""
    })

    return render(request, "result.html", {
        "title": title,
        "columns": columns,
        "rows": rows,
        "export_query": export_query
    })


def export_csv(request):
    view = request.GET.get("view")
    course_id = request.GET.get("courseId")
    student_id = request.GET.get("studentId")

    title, columns, rows = build_olap_data(view, course_id, student_id)

    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="olap_report.csv"'
    response.write("\ufeff")

    writer = csv.writer(response, delimiter=";")
    writer.writerow([title])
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