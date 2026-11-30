"""Which tutor languages a student may use right now.

Access is the intersection of two things: the courses a student is enrolled in,
and the per-switch feature flags that say a tutor is currently on. Single source
of truth for both, because the nav link, the agent picker, new-conversation
validation, and the send endpoint all have to agree — if they disagree, a
student is either shown an agent they can't use or blocked from one they should
have.
"""

from app.models import FeatureFlag

# One row per tutor switch on the staff admin page:
# (flag id, course type it serves, agent language it unlocks, admin label).
#
# Ordered so callers get a stable, predictable language list. A course may have
# several rows — CS2 gets both the classroom Python tutor and the Final Project
# helper, and each is switched on and off independently.
TUTOR_SWITCHES = (
    ("tutor_available_apcsa", "APCSA", "java", "AI Tutor — AP CSA (Java)"),
    ("tutor_available_cs2", "CS2", "python", "AI Tutor — CS2 (Python)"),
    ("tutor_available_final_project", "CS2", "final_project", "AI Tutor — CS2 Final Project"),
    ("tutor_available_cs1", "CS1", "html", "AI Tutor — Web Dev (HTML/CSS)"),
    ("tutor_available_team", "team", "ftc", "AI Tutor — Robotics Team (FTC)"),
)

FLAG_LABELS = {flag: label for flag, _, _, label in TUTOR_SWITCHES}


def enabled_flags():
    """Ids of the tutor switches that are currently on."""
    return set(
        FeatureFlag.objects
        .filter(id__in=FLAG_LABELS, enabled=True)
        .values_list("id", flat=True)
    )


def tutor_languages(student):
    """Agent languages this student may use right now, e.g. ``["java", "python"]``.

    Empty when they're enrolled in none of the tutor courses, or when every
    switch for the courses they are in has been turned off.
    """
    enrolled = set(student.courses.values_list("type", flat=True))
    enabled = enabled_flags()
    return [
        language for flag, course_type, language, _ in TUTOR_SWITCHES
        if course_type in enrolled and flag in enabled
    ]
