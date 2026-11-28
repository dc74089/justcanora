"""Staff UI for shark-tank projects: bulk-create a term's groups, then fill in
domains and assign members one project at a time.

Everything here only edits local rows. Pushing accounts to the webserver is
still `manage.py provision_webserver --shark` (see webserver-runbook.md), so
changing a login after provisioning does not change it on the box.
"""

import re

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from app.models import Course, SharkProject, Student
from app.tasks import webserver_creds as ws
from app.views.enrollment import SEARCH_LIMIT, _redirect_back, _year_choices, search_students

SEMESTER_CHOICES = [(1, "Semester 1"), (2, "Semester 2")]


class SharkProjectForm(forms.ModelForm):
    class Meta:
        model = SharkProject
        fields = ["name", "domain", "username", "password", "year", "semester", "period", "group_number"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "domain": forms.TextInput(attrs={"class": "form-control", "placeholder": "example.com"}),
            "username": forms.TextInput(attrs={"class": "form-control"}),
            "password": forms.TextInput(attrs={"class": "form-control font-monospace"}),
            "year": forms.Select(attrs={"class": "form-select"}),
            "semester": forms.Select(choices=SEMESTER_CHOICES, attrs={"class": "form-select"}),
            "period": forms.NumberInput(attrs={"class": "form-control"}),
            "group_number": forms.NumberInput(attrs={"class": "form-control"}),
        }
        help_texts = {
            "domain": "The group's real registered domain, without https://.",
            "username": "Leave blank to use shark<year>s<semester>p<period>g<group>, e.g. shark2627s1p2g1.",
            "password": "Leave blank to generate one.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.provisioned_at:
            for name in ("domain", "username", "password"):
                self.fields[name].help_text = ("Already provisioned: changing this here won't change it on "
                                               "the webserver.")

    def clean_domain(self):
        domain = (self.cleaned_data.get("domain") or "").strip().lower()
        domain = re.sub(r"^https?://", "", domain).rstrip("/")
        if domain and not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", domain):
            raise forms.ValidationError("That doesn't look like a domain, e.g. example.com.")
        return domain or None

    def clean_username(self):
        username = (self.cleaned_data.get("username") or "").strip()
        if username and ws.username_taken(username, exclude_project=self.instance):
            raise forms.ValidationError(f"{username} is already another account's login.")
        return username or None

    def clean(self):
        cleaned = super().clean()
        # The blank-username fallback is derived from term/period/group, so
        # check that one for collisions too.
        if (not cleaned.get("username") and cleaned.get("year") and cleaned.get("period") is not None
                and cleaned.get("group_number") is not None):
            derived = ws.shark_username(cleaned["year"], cleaned.get("semester"),
                                        cleaned["period"], cleaned["group_number"])
            if ws.username_taken(derived, exclude_project=self.instance):
                self.add_error("username", f"{derived} is already another account's login. Pick one by hand.")
        return cleaned

    def save(self, commit=True):
        project = super().save(commit=False)
        ws.prepare_shark(project, persist=False)
        if commit:
            project.save()
            self.save_m2m()
        return project


class BulkCreateForm(forms.Form):
    year = forms.ChoiceField(choices=Course.academic_years, widget=forms.Select(attrs={"class": "form-select"}))
    semester = forms.TypedChoiceField(choices=SEMESTER_CHOICES, coerce=int,
                                      widget=forms.Select(attrs={"class": "form-select"}))
    periods = forms.CharField(widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "1, 3, 5"}),
                              help_text="Comma-separated.")
    groups = forms.IntegerField(min_value=1, max_value=20, label="Groups per period",
                                widget=forms.NumberInput(attrs={"class": "form-control"}))

    def clean_periods(self):
        raw = [p for p in re.split(r"[,\s]+", self.cleaned_data["periods"]) if p]
        if not raw or not all(p.isdigit() for p in raw):
            raise forms.ValidationError("List period numbers, like 1, 3, 5.")
        return sorted({int(p) for p in raw})


def _term(request):
    year = request.GET.get("year") or settings.CURRENT_ACADEMIC_YEAR
    semester = request.GET.get("semester", "")
    semester = int(semester) if semester in ("1", "2") else settings.CURRENT_SEMESTER
    return year, semester


def _index_url(year, semester):
    return f"{reverse('shark_index')}?year={year}&semester={semester}"


def _term_projects(year, semester):
    return SharkProject.objects.filter(year=year, semester=semester)


@staff_member_required
def index(request):
    year, semester = _term(request)
    projects = _term_projects(year, semester).prefetch_related("members").order_by("period", "group_number", "name")

    return render(request, "app/admin/shark/index.html", {
        "year": year,
        "semester": semester,
        "years": _year_choices(),
        "semesters": SEMESTER_CHOICES,
        "projects": projects,
        "bulk_form": BulkCreateForm(initial={"year": year, "semester": semester, "groups": 6}),
    })


@staff_member_required
@require_POST
def bulk_create(request):
    form = BulkCreateForm(request.POST)
    if not form.is_valid():
        for field, errors in form.errors.items():
            messages.error(request, f"{field}: {' '.join(errors)}")
        return redirect("shark_index")

    year, semester = form.cleaned_data["year"], form.cleaned_data["semester"]
    existing = set(_term_projects(year, semester).values_list("period", "group_number"))
    created, skipped, no_login = [], 0, []

    for period in form.cleaned_data["periods"]:
        for group in range(1, form.cleaned_data["groups"] + 1):
            if (period, group) in existing:
                skipped += 1
                continue
            project = SharkProject(name=f"Period {period} Group {group}", year=year, semester=semester,
                                   period=period, group_number=group)
            # Generated logins include the term, so this only trips if someone
            # hand-named an account the same way. Leave those for staff to name.
            if ws.username_taken(ws.shark_username(year, semester, period, group)):
                project.username = None
                project.password = SharkProject.gen_password()
                no_login.append(project)
            else:
                ws.prepare_shark(project, persist=False)
            project.save()
            created.append(project)

    if created:
        messages.success(request, f"Created {len(created)} project{'s' if len(created) != 1 else ''}.")
    if skipped:
        messages.info(request, f"Skipped {skipped} that already existed.")
    if no_login:
        labels = ", ".join(p.label() for p in no_login)
        messages.warning(request, f"{labels}: the usual login is taken by another account, so these have no "
                                  f"username yet. Set one on each project's page.")
    return redirect(_index_url(year, semester))


@staff_member_required
def project_detail(request, pk):
    project = get_object_or_404(SharkProject, pk=pk)
    query = request.GET.get("q", "").strip()
    members = project.members.order_by("fname", "lname")

    # Classmates are the students in this period's CS1 section, which is
    # almost always where a group comes from. Search covers everyone else.
    classmates = Student.objects.none()
    if project.period is not None:
        classmates = (Student.objects
                      .filter(courses__type="CS1", courses__year=project.year, courses__period=project.period)
                      .filter(Q(courses__semester=project.semester) | Q(courses__semester__isnull=True))
                      .exclude(pk__in=members.values("pk"))
                      .distinct()
                      .order_by("fname", "lname"))

    results = None
    if query:
        results = search_students(query).exclude(pk__in=members.values("pk"))[:SEARCH_LIMIT]

    # Who's already in a group this term, so the picker can flag double-booking.
    taken = {}
    for other in (_term_projects(project.year, project.semester).exclude(pk=project.pk)
                  .prefetch_related("members")):
        for m in other.members.all():
            taken.setdefault(m.pk, []).append(other)

    def annotate(students):
        rows = [{"student": s, "other_projects": taken.get(s.pk, [])} for s in students]
        # Unassigned students first; they're who you're usually looking for.
        return sorted(rows, key=lambda r: bool(r["other_projects"]))

    return render(request, "app/admin/shark/project.html", {
        "project": project,
        "members": members,
        "classmates": annotate(classmates),
        "query": query,
        "results": annotate(results) if results is not None else None,
        "form": SharkProjectForm(instance=project),
        "missing": [label for label, value in (("a domain", project.domain), ("a login", project.username),
                                               ("a password", project.password)) if not value],
    })


@staff_member_required
@require_POST
def project_edit(request, pk):
    project = get_object_or_404(SharkProject, pk=pk)
    form = SharkProjectForm(request.POST, instance=project)
    if form.is_valid():
        form.save()
        messages.success(request, "Project details saved.")
    else:
        for field, errors in form.errors.items():
            messages.error(request, f"{field}: {' '.join(errors)}")
    return redirect("shark_project", pk=project.pk)


@staff_member_required
@require_POST
def project_delete(request, pk):
    project = get_object_or_404(SharkProject, pk=pk)
    year, semester, label = project.year, project.semester, project.label()
    project.delete()
    messages.success(request, f"Deleted {label}.")
    return redirect(_index_url(year, semester))


@staff_member_required
@require_POST
def add_members(request, pk):
    project = get_object_or_404(SharkProject, pk=pk)
    ids = [s for s in request.POST.getlist("student") if s.isdigit()]
    students = list(Student.objects.filter(pk__in=ids))

    if students:
        project.members.add(*students)
        names = ", ".join(s.full_name() for s in students)
        messages.success(request, f"Added {names} to {project.label()}.")
    else:
        messages.warning(request, "No students selected.")
    return _redirect_back(request, reverse("shark_project", args=[project.pk]))


@staff_member_required
@require_POST
def remove_member(request, pk):
    project = get_object_or_404(SharkProject, pk=pk)
    student = get_object_or_404(Student, pk=request.POST.get("student"))
    project.members.remove(student)
    messages.success(request, f"Removed {student.full_name()} from {project.label()}.")
    return _redirect_back(request, reverse("shark_project", args=[project.pk]))
