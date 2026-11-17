"""Teacher read-only lookup and scoped incident-report workspace."""
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from core.forms import TeacherIncidentReportForm, TeacherIncidentReviewForm
from core.models import DisciplinaryCode, StaffRole, TeacherIncidentReport, get_user_profile
from core.permissions import ADMIN_ROLES, role_required
from core.services.teacher_conduct import (
    review_teacher_incident, submit_teacher_incident, teacher_incidents_for_user,
)
from core.services.teacher_lookup import (
    lookup_teacher_students, teacher_students, validate_lookup_at,
)
from tenancy.entitlements import feature_enabled


TEACHER_REPORT_ROLES = (*ADMIN_ROLES, StaffRole.HOUSEMASTER, StaffRole.TEACHER)


def _bind_service_errors(form, error):
    if hasattr(error, "message_dict"):
        for field, errors in error.message_dict.items():
            form.add_error(field if field in form.fields else None, errors)
    else:
        form.add_error(None, error)


@never_cache
@login_required
@role_required(StaffRole.TEACHER)
@require_GET
def student_lookup(request):
    query = request.GET.get("q", "").strip()
    at_str = request.GET.get("at", "").strip()
    at_dt = None
    at_error = None
    if at_str:
        try:
            at_dt = validate_lookup_at(at_str)
        except ValidationError as error:
            at_error = error.message if hasattr(error, "message") else str(error)

    students = []
    if not at_error and query and len(query) >= 2:
        try:
            students = lookup_teacher_students(
                request.user,
                query,
                include_passes=feature_enabled("exeat_gate"),
                at=at_dt,
            )
        except ValidationError as error:
            at_error = error.message if hasattr(error, "message") else str(error)
            students = []

    context = {
        "query": query,
        "query_too_short": bool(query) and len(query) < 2,
        "at_value": at_str,
        "checked_at": at_dt,
        "at_error": at_error,
        "students": students,
        "hide_global_search": True,
    }
    template = "core/teachers/partials/student_results.html" if request.htmx else "core/teachers/student_lookup.html"
    return render(request, template, context)


@never_cache
@login_required
@role_required(*TEACHER_REPORT_ROLES)
@require_GET
def incident_list(request):
    reports = teacher_incidents_for_user(request.user).select_related(
        "student", "student__house", "reported_by", "reviewed_by",
    ).order_by("-created_at", "-pk")
    query = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    if query:
        reports = reports.filter(Q(student__full_name__icontains=query) | Q(student__admission_no__icontains=query) | Q(offense__icontains=query))
    if status in TeacherIncidentReport.Status.values:
        reports = reports.filter(status=status)
    else:
        status = ""
    page = Paginator(reports, 20).get_page(request.GET.get("page"))
    pagination_query = request.GET.copy()
    pagination_query.pop("page", None)
    return render(request, "core/teachers/incident_list.html", {
        "reports_page": page, "query": query, "status": status,
        "status_choices": TeacherIncidentReport.Status.choices,
        "pagination_query": pagination_query.urlencode(),
    })


@never_cache
@login_required
@role_required(StaffRole.TEACHER)
@require_http_methods(["GET", "POST"])
def incident_create(request):
    selected_id = request.POST.get("student") if request.method == "POST" else request.GET.get("student_id")
    category = request.GET.get("category")
    initial = {"student": selected_id}
    if request.method == "GET" and category:
        code_obj = None
        if category == "absent":
            code_obj = DisciplinaryCode.objects.filter(is_active=True).filter(
                Q(code="absent") | Q(name__iexact="Absent from class")
            ).first()
        else:
            code_obj = DisciplinaryCode.objects.filter(is_active=True).filter(
                Q(code=category) | Q(name__iexact=category)
            ).first()
        if code_obj:
            initial["code"] = code_obj.pk

    form = TeacherIncidentReportForm(
        request.POST if request.method == "POST" else None,
        initial=initial, user=request.user,
    )
    form.fields["student"].queryset = teacher_students(request.user)
    form.fields["student"].widget = forms.HiddenInput()
    try:
        selected_student = form.fields["student"].clean(selected_id) if selected_id else None
    except ValidationError:
        selected_student = None
    if request.method == "POST" and form.is_valid():
        try:
            report = submit_teacher_incident(actor=request.user, **form.cleaned_data)
        except ValidationError as error:
            _bind_service_errors(form, error)
        else:
            messages.success(request, "Incident recorded." if report.status == TeacherIncidentReport.Status.RECORDED else "Report submitted for leadership review.")
            return redirect("core:teacher_incident_detail", pk=report.pk)
    query = request.GET.get("q", "").strip()
    return render(request, "core/teachers/incident_create.html", {
        "form": form, "selected_student": selected_student, "query": query,
        "query_too_short": bool(query) and len(query) < 2,
        "students": lookup_teacher_students(request.user, query, include_passes=False) if not selected_student else [],
        "select_student": True,
    })


@never_cache
@login_required
@role_required(*TEACHER_REPORT_ROLES)
@require_http_methods(["GET", "POST"])
def incident_detail(request, pk):
    report = get_object_or_404(teacher_incidents_for_user(request.user).select_related(
        "student", "student__house", "academic_term", "reported_by", "reviewed_by",
    ), pk=pk)
    profile = get_user_profile(request.user)
    is_reviewer = bool(
        request.user.is_superuser or (profile and profile.role in (*ADMIN_ROLES, StaffRole.HOUSEMASTER))
    ) and report.reported_by_id != request.user.pk
    form = TeacherIncidentReviewForm(request.POST if request.method == "POST" else None)
    if request.method == "POST":
        if not is_reviewer:
            raise PermissionDenied("Only independent leadership may decide this report.")
        if form.is_valid():
            try:
                review_teacher_incident(report, actor=request.user, **form.cleaned_data)
            except ValidationError as error:
                _bind_service_errors(form, error)
            else:
                messages.success(request, "Review decision saved.")
                return redirect("core:teacher_incident_detail", pk=report.pk)
    return render(request, "core/teachers/incident_detail.html", {
        "report": report, "form": form,
        "can_review_report": is_reviewer and report.status == TeacherIncidentReport.Status.PENDING,
    })
