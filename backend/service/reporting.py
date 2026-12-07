"""Graduate application reports and chart counts for the programs a user can view."""

from collections import Counter
from datetime import date
from hashlib import sha256
import json
import re

from fastapi import HTTPException

from backend.clients import database
from backend.service import accounts, applications, programs


REPORT_TYPES = {
    "current-applicants": "Current Degree Applicants Report",
    "custom": "Custom application report",
    "recommended": "Recommended or matriculating applicants",
    "denied-deferred": "Denied or deferred applications",
    "in-review": "Applications in review",
    "graphical": "Graphical analysis",
    "applicant-status": "Degree Applicant Status Report",
}

SUMMARY = {
    "applicant_name": "Applicant", "degree_program": "Degree Program",
    "campus": "Campus", "term": "Term", "status": "Application Status", "decision": "Decision",
}
DETAILS = {
    "degree_level": "Program degree level",
    "preferred_pronoun": "Preferred pronoun", "mailing_address": "Mailing address",
    "email": "Email address", "phone": "Phone", "date_of_birth": "Date of birth",
    "citizenship": "Citizenship", "country_of_birth": "Country of birth",
    "legal_residence_country": "Country of legal residence", "visa": "Visa",
    "military_affiliation": "Military affiliation", "previous_ua_affiliation": "Previous UA affiliation",
    "resident_tuition_eligibility": "Resident tuition eligibility", "gender": "Gender",
    "ethnicity": "Ethnicity", "application_fee": "Program application fee",
    "payment": "Application fee payment information", "submission_date": "Submission date",
    "education_degree_name": "Name of prior degree", "university_name": "University",
    "degree_type": "Prior degree type", "degree_name": "Prior degree name",
    "total_credits": "Total credits", "degree_start_date": "Degree start date",
    "degree_received_date": "Date degree received", "cumulative_gpa": "Cumulative GPA",
    "official_transcripts": "Official transcripts", "prior_ua_degree": "Prior UA degree",
}
MATERIALS = {
    "resume": "CV or resume", "personal_statement": "Personal statement",
    **{f"reference_{number}_{field}": f"Reference {number} {field}"
       for number in (1, 2, 3) for field in ("name", "title", "affiliation", "contact")},
    "recommendation_requests": "Recommendation requests",
    "recommendation_receipts": "Received recommendations",
    "sponsor_information": "Sponsor information", "ta_ra_experience": "TA or RA experience",
    "funding_information": "Funding needs", "english_test_date": "English test date",
    "english_proficiency_score": "English proficiency score",
    "supplemental_responses": "Program-specific question responses",
}
FIELDS = SUMMARY | DETAILS | MATERIALS
FILTER_FIELDS = {key: FIELDS[key] for key in (
    "applicant_name", "citizenship", "visa", "military_affiliation", "previous_ua_affiliation",
    "resident_tuition_eligibility", "degree_program", "campus", "term", "ethnicity",
    "sponsor_information", "ta_ra_experience", "funding_information", "english_test_date",
    "english_proficiency_score", "supplemental_responses", "status", "decision",
)}
DIMENSIONS = {key: FIELDS[key] for key in (
    "degree_program", "degree_level", "ethnicity", "legal_residence_country", "gender", "campus",
    "degree_type", "prior_ua_degree", "term", "status", "decision",
)}


def _clean(value):
    return str(value).strip() if value is not None else ""


def _related_records(application_ids):
    decisions, transcripts, requests, receipts = {}, {}, {}, {}
    if not application_ids:
        return decisions, transcripts, requests, receipts

    ids = (json.dumps(application_ids),)
    scope = " WHERE application_id IN (SELECT value FROM json_each(?))"
    with database.connect() as db:
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "graduate_college_decisions" in tables:
            decisions = dict(db.execute("SELECT application_id, decision FROM graduate_college_decisions" + scope, ids))
        if "official_transcripts" in tables:
            transcripts = dict(db.execute("SELECT application_id, filename FROM official_transcripts" + scope, ids))
        for app_id, name, stamp in db.execute(
            "SELECT application_id, recipient_name, created_at FROM recommendation_requests" + scope + " ORDER BY id", ids
        ):
            requests.setdefault(app_id, []).append(f"{name} ({stamp})")
        if "recommendation_letters" in tables:
            for app_id, name, stamp in db.execute(
                "SELECT application_id, reference_name, submitted_at FROM recommendation_letters"
                + scope + " ORDER BY reference_number, id", ids
            ):
                receipts.setdefault(app_id, []).append(f"{name} ({stamp})")
    return decisions, transcripts, requests, receipts


def _prior_ua_degree(fields):
    school = _clean(fields.get("university_name")).casefold()
    received = _clean(fields.get("degree_received_date"))
    if not school or not received:
        return ""
    try:
        if date.fromisoformat(received) > date.today():
            return "No"
    except ValueError:
        return ""
    return "Yes" if school in {"university of arizona", "the university of arizona", "uarizona"} else "No"


def _responses(fields, program):
    labels = {
        "program_question_" + sha256(q.strip().casefold().encode()).hexdigest()[:12]: q
        for q in program.get("custom_questions") or []
    }
    return "\n".join(
        f"{labels.get(key, 'Archived question ' + key[-12:])}: {value}"
        for key, value in fields.items() if re.fullmatch(r"program_question_[0-9a-f]{12}", key) and value
    )


def _report_row(app, program, decision, transcript, requests, receipts):
    fields = app.get("fields") or {}
    row = {key: _clean(fields.get(key)) for key in FIELDS}
    for key in ("term", "campus", "status", "submission_date"):
        row[key] = _clean(app.get(key))
    row.update(
        applicant_name=_clean(fields.get("full_name") or app.get("applicant_name") or app.get("full_name")),
        degree_program=_clean(program.get("degree_name") or app.get("degree_program") or app.get("degree_name")),
        email=_clean(fields.get("email_address") or app.get("email")),
        decision=decision,
        degree_level=_clean(program.get("degree_level")),
        application_fee=_clean(program.get("application_fee")),
        payment=_clean(app.get("payment") or fields.get("payment") or fields.get("payment_status")),
        official_transcripts=transcript or row["official_transcripts"],
        recommendation_requests="\n".join(requests),
        recommendation_receipts="\n".join(receipts),
        supplemental_responses=_responses(fields, program),
        prior_ua_degree=_prior_ua_degree(fields),
    )
    return row


def report(actor, report_type, program_id=None, columns=None, filters=None, dimension="degree_program"):
    accounts.require_role(actor, {"administrator", "advisor"})
    available = programs.list_programs(actor)
    by_id = {program["id"]: program for program in available}
    if program_id is not None and program_id not in by_id:
        raise HTTPException(404, "Degree program not found")
    if report_type not in REPORT_TYPES or dimension not in DIMENSIONS:
        raise HTTPException(422, "Unknown report type or chart dimension")
    if program_id is None and (
        report_type in {"current-applicants", "custom", "recommended", "denied-deferred", "in-review"}
        or (report_type == "graphical" and dimension not in {"degree_program", "degree_level"})
    ):
        raise HTTPException(422, "Select a degree program")

    filters = filters or {}
    if set(filters) - FILTER_FIELDS.keys() or (columns is not None and (not columns or set(columns) - FIELDS.keys())):
        raise HTTPException(422, "Select valid report fields")
    if report_type == "custom":
        selected = list(dict.fromkeys(columns or SUMMARY))
    elif report_type in {"applicant-status", "graphical"}:
        selected = list(SUMMARY)
    elif report_type in {"recommended", "denied-deferred"}:
        selected = list(SUMMARY | DETAILS)
    else:
        selected = list(FIELDS)

    records = [app for app in applications.list_applications(actor)
               if program_id is None or app["program_id"] == program_id]
    decisions, transcripts, requests, receipts = _related_records([app["id"] for app in records])
    rows, counts = [], Counter()
    for app in records:
        app_id = app["id"]
        status = app.get("status")
        decision = decisions.get(app_id, "")
        if status == "Intent to Matriculate":
            decision = status
        elif status == "Denied":
            decision = "Deny"

        if report_type == "current-applicants" and status not in applications.REVIEWABLE_STATUSES:
            continue
        if report_type == "graphical" and status not in applications.REVIEWABLE_STATUSES | {"In Process"}:
            continue
        if report_type == "recommended" and decision not in {"Recommend", "Intent to Matriculate"}:
            continue
        if report_type == "denied-deferred" and decision not in {"Deny", "Defer"}:
            continue
        if report_type == "in-review" and status != "In Review":
            continue
        if report_type == "applicant-status" and status in applications.FINAL_STATES:
            decision = status

        row = _report_row(app, by_id.get(app["program_id"], {}), decision,
                          transcripts.get(app_id), requests.get(app_id, []), receipts.get(app_id, []))
        if not _matches(row, filters):
            continue
        rows.append({field: row[field] for field in selected})
        if report_type == "graphical":
            label = row[dimension] or "Not recorded"
            counts[label.title() if dimension == "campus" else label] += 1
    return {"columns": selected, "rows": rows, "chart": dict(sorted(counts.items())), "programs": available}


def _matches(row, filters):
    for field, value in filters.items():
        query = _clean(value).casefold()
        if not query:
            continue
        actual = row[field].casefold()
        if field in {"applicant_name", "supplemental_responses", "sponsor_information", "ta_ra_experience", "funding_information"}:
            if query not in actual:
                return False
        elif query != actual:
            return False
    return True
