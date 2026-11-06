"""Staff UI for course enrollments, viewed per course or per student.

Most courses mirror a Canvas section and are filled in by the importer, which
replaces the whole roster on every run, so edits made here to a Canvas course
only last until the next import. Manual courses (``Course.is_manual``), such as
the FTC team, exist only here and the importer never touches them.
"""

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from app.models import Course, Student

SEARCH_LIMIT = 50


class CourseForm(forms.ModelForm):
    class Meta:
        model = Course
        fields = ["name", "type", "year", "semester", "period"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "type": forms.Select(attrs={"class": "form-select"}),
            "year": forms.Select(attrs={"class": "form-select"}),
            "semester": forms.Select(
                choices=[("", "Year-long"), (1, "Semester 1"), (2, "Semester 2")],
                attrs={"class": "form-select"},
            ),
            "period": forms.NumberInput(attrs={"class": "form-control", "placeholder": "None"}),
        }
        help_texts = {
            "type": "Robotics Team courses unlock the FTC tutor for their students.",
        }

    def clean_semester(self):
        # The Select hands back "1"/"2"/"" and IntegerField coerces it; just
        # keep junk out.
        semester = self.cleaned_data.get("semester")
        if semester not in (None, 1, 2):
            raise forms.ValidationError("Pick semester 1, 2, or year-long.")
        return semester


def search_students(query):
    """Students matching every word of ``query`` against name or email.

    A bare number also matches a student id, since that's what Canvas shows.
    """
    terms = query.split()
    if not terms:
        return Student.objects.none()

    filt = Q()
    for term in terms:
        filt &= Q(fname__icontains=term) | Q(lname__icontains=term) | Q(email__icontains=term)

    if len(terms) == 1 and terms[0].isdigit():
        filt |= Q(id=int(terms[0]))

    return Student.objects.filter(filt).order_by("fname", "lname")


def _redirect_back(request, fallback):
    """Return to the page that posted the form, as long as it's on this site."""
    target = request.POST.get("next", "")
    if url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()},
                                       require_https=request.is_secure()):
        return redirect(target)
    return redirect(fallback)


def _year_choices():
    return Course._meta.get_field("year").choices


@staff_member_required
def index(request):
    year = request.GET.get("year") or settings.CURRENT_ACADEMIC_YEAR
    query = request.GET.get("q", "").strip()

    courses = (
        Course.objects.filter(year=year)
        .annotate(num_students=Count("students"))
        .order_by("is_manual", "semester", "period", "name")
    )

    return render(request, "app/admin/enrollment/index.html", {
        "year": year,
        "years": _year_choices(),
        "canvas_courses": [c for c in courses if not c.is_manual],
        "manual_courses": [c for c in courses if c.is_manual],
        "query": query,
        "results": search_students(query)[:SEARCH_LIMIT] if query else None,
    })


@staff_member_required
def course_new(request):
    if request.method == "POST":
        form = CourseForm(request.POST)
        if form.is_valid():
            course = form.save(commit=False)
            course.is_manual = True
            course.save()
            messages.success(request, f"Created {course.name}.")
            return redirect("enrollment_course", pk=course.pk)
    else:
        form = CourseForm(initial={"year": settings.CURRENT_ACADEMIC_YEAR, "type": "team"})

    return render(request, "app/admin/enrollment/course_form.html", {"form": form})


@staff_member_required
def course_detail(request, pk):
    course = get_object_or_404(Course, pk=pk)
    query = request.GET.get("q", "").strip()

    results = None
    if query:
        results = search_students(query).exclude(courses=course)[:SEARCH_LIMIT]

    return render(request, "app/admin/enrollment/course.html", {
        "course": course,
        "roster": course.students.order_by("fname", "lname"),
        "query": query,
        "results": results,
        "form": CourseForm(instance=course) if course.is_manual else None,
    })


@staff_member_required
@require_POST
def course_edit(request, pk):
    # Canvas courses get their details from the importer, so only manual ones
    # are editable here.
    course = get_object_or_404(Course, pk=pk, is_manual=True)
    form = CourseForm(request.POST, instance=course)
    if form.is_valid():
        form.save()
        messages.success(request, "Course details saved.")
    else:
        for field, errors in form.errors.items():
            messages.error(request, f"{field}: {' '.join(errors)}")
    return redirect("enrollment_course", pk=course.pk)


@staff_member_required
@require_POST
def course_delete(request, pk):
    course = get_object_or_404(Course, pk=pk, is_manual=True)
    name = course.name
    course.delete()
    messages.success(request, f"Deleted {name}.")
    return redirect("enrollment_index")


@staff_member_required
def student_detail(request, pk):
    student = get_object_or_404(Student, pk=pk)
    enrolled = student.courses.order_by("-year", "is_manual", "semester", "period")
    current_ids = set(student.current_courses().values_list("pk", flat=True))

    addable = (
        Course.objects.filter(year=settings.CURRENT_ACADEMIC_YEAR)
        .exclude(pk__in=enrolled.values("pk"))
        .order_by("is_manual", "semester", "period", "name")
    )

    return render(request, "app/admin/enrollment/student.html", {
        "student": student,
        "enrollments": [{"course": c, "current": c.pk in current_ids} for c in enrolled],
        "addable_manual": [c for c in addable if c.is_manual],
        "addable_canvas": [c for c in addable if not c.is_manual],
    })


@staff_member_required
@require_POST
def enroll(request):
    """Add one or more students to a course.

    Accepts ``course`` and repeated ``student`` values, so the course page can
    add a batch of search results and the student page can add one course.
    """
    course = get_object_or_404(Course, pk=request.POST.get("course"))
    ids = [s for s in request.POST.getlist("student") if s.isdigit()]
    students = list(Student.objects.filter(pk__in=ids))

    if students:
        course.students.add(*students)
        names = ", ".join(s.full_name() for s in students)
        messages.success(request, f"Added {names} to {course.name}.")
    else:
        messages.warning(request, "No students selected.")

    return _redirect_back(request, reverse("enrollment_course", args=[course.pk]))


@staff_member_required
@require_POST
def unenroll(request):
    course = get_object_or_404(Course, pk=request.POST.get("course"))
    student = get_object_or_404(Student, pk=request.POST.get("student"))
    course.students.remove(student)
    messages.success(request, f"Removed {student.full_name()} from {course.name}.")
    return _redirect_back(request, reverse("enrollment_course", args=[course.pk]))
