"""SRS 9.2.6 and 9.2.7: retrieve and filter applications for one degree program.

Administrators see every application for the program. Advisors see only
programs they are assigned to. Reviewers see only applications assigned to them
that are ready for review (same rules as the existing reviewer view).
"""
from fastapi import HTTPException

from backend.clients import database
from backend.service import applications
from backend.service.accounts import require_role
from backend.service.review_committee import REVIEW_READY_STATUS


def _norm(value):
    return str(value if value is not None else "").strip().casefold()


def _scalar_top_level(application):
    return {
        key: value for key, value in application.items()
        if isinstance(value, (str, int, float, bool)) or value is None
    }


def _lookup(application, key):
    """Find a filter key among top-level values, then among application fields."""
    top = _scalar_top_level(application)
    if key in top:
        return True, top[key]
    fields = application.get("fields") or {}
    if key in fields:
        return True, fields[key]
    return False, None


def _visible_to(program_id, actor):
    role = actor["user_type"]
    in_program = [
        a for a in database.applications() if a["program_id"] == program_id
    ]
    if role == "administrator":
        return [applications._public(a, actor) for a in in_program]
    if role == "advisor":
        if program_id not in (actor.get("assigned_program_ids") or []):
            raise HTTPException(403, "You are not authorized for this degree program")
        return [applications._public(a, actor) for a in in_program]
    # Reviewer: assigned and review-ready only; internal review notes removed.
    assigned = {
        a["application_id"]
        for a in database.review_assignments(reviewer_id=actor["id"])
    }
    visible = []
    for application in in_program:
        if application["id"] in assigned and application.get("status") == REVIEW_READY_STATUS:
            result = dict(application)
            result.pop("review", None)
            visible.append(result)
    return visible


def list_program_applications(program_id, actor, filters):
    require_role(actor, {"administrator", "advisor", "reviewer"})
    if not any(p["id"] == program_id for p in database.programs()):
        raise HTTPException(404, "Degree program not found")

    if filters and actor["user_type"] == "reviewer":
        raise HTTPException(403, "Reviewers cannot filter applicants")

    records = _visible_to(program_id, actor)

    for key, wanted in filters.items():
        if not any(_lookup(record, key)[0] for record in records) and records:
            raise HTTPException(422, f"Unknown filter field: {key}")
        records = [
            record for record in records
            if (lambda found: found[0] and _norm(found[1]) == _norm(wanted))(_lookup(record, key))
        ]
    return records