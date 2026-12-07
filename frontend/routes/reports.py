import csv
import io

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from backend.service import accounts, applications, programs, reporting

router = APIRouter()
templates = Jinja2Templates(directory="frontend/templates")
NO_STORE = {"Cache-Control": "no-store"}


def _report_actor(request):
    role = request.url.path.split("/")[1]
    actor = getattr(request.state, "user", None)
    if actor is None:
        actor = accounts.session_user(request.cookies.get("gdas_session", ""))
    accounts.require_role(actor, {role})
    return actor


def _options(request):
    params = request.query_params
    report_type = params.get("report_type", "current-applicants")
    if report_type not in reporting.REPORT_TYPES:
        raise HTTPException(422, "Unknown report type")
    program = params.get("program_id")
    try:
        program_id = int(program) if program else None
    except ValueError:
        raise HTTPException(422, "Select a degree program") from None
    columns = params.getlist("column")
    if not columns and "select_columns" not in params:
        columns = None
    return {
        "report_type": report_type,
        "program_id": program_id,
        "columns": columns,
        "filters": {key: params[key].strip() for key in reporting.FILTER_FIELDS
                    if params.get(key, "").strip()},
        "dimension": params.get("dimension", "degree_program"),
    }


REPORT_NAV = {
    "current-applicants": "Current applicants",
    "custom": "Custom report",
    "recommended": "Recommended / matriculating",
    "denied-deferred": "Denied / deferred",
    "in-review": "In review",
    "graphical": "Graphical analysis",
    "applicant-status": "Status history",
}
TEXT_FILTERS = {"applicant_name", "sponsor_information", "ta_ra_experience",
                "funding_information", "supplemental_responses"}
SAVED_FILTERS = ("citizenship", "visa", "previous_ua_affiliation",
                 "resident_tuition_eligibility", "english_test_date", "english_proficiency_score")
ETHNICITIES = ("caucasian", "hispanic", "black", "european", "asian", "indian",
               "american_indian", "arabic_middle_eastern", "other")


def _choice_pairs(key, values):
    unique = {}
    for value in values:
        value = str(value or "").strip()
        if value:
            unique.setdefault(value.casefold(), value)
    return [
        (value, value.replace("_", " ").title()
         if key in {"campus", "ethnicity", "military_affiliation"} else value)
        for value in sorted(unique.values(), key=str.casefold)
    ]


def _filter_choices(actor, available, report_type, program_id, filters):
    records = applications.list_applications(actor)
    authorized_ids = {program["id"] for program in available}
    records = [row for row in records if row["program_id"] in authorized_ids]
    decisions = {
        "recommended": ("Recommend", "Intent to Matriculate"),
        "denied-deferred": ("Deny", "Defer"),
        "applicant-status": ("Recommend", "Deny", "Defer", "Intent to Matriculate", "Accepted", "Denied"),
    }.get(report_type, ("Recommend", "Deny", "Defer", "Intent to Matriculate"))
    statuses = {
        "current-applicants": ("Submitted", "Needs Information", "In Review"),
        "in-review": ("In Review",),
        "graphical": ("In Process", "Submitted", "Needs Information", "In Review"),
    }.get(report_type, ("In Process", "Submitted", "Needs Information", "In Review",
                        "Accepted", "Denied", "Intent to Matriculate"))

    def choices(scope):
        ids = {program["id"] for program in scope}
        rows = [row for row in records if row["program_id"] in ids]
        values = {
            "term": [term for program in scope for term in program.get("terms_offered") or []]
                    + [row.get("term") for row in rows],
            "campus": [campus for program in scope for campus in program.get("campus_offered") or []]
                      + [row.get("campus") for row in rows],
            "status": statuses,
            "decision": decisions,
            "military_affiliation": ("yes", "no"),
            "ethnicity": ETHNICITIES,
            **{key: [(row.get("fields") or {}).get(key) for row in rows] for key in SAVED_FILTERS},
        }
        return {key: _choice_pairs(key, items) for key, items in values.items()}

    by_program = {"": choices(available)}
    by_program.update({str(program["id"]): choices([program]) for program in available})
    selected = {key: list(items) for key, items in
                by_program.get(str(program_id), by_program[""]).items()}
    for key, value in filters.items():
        if key in selected and value and not any(v.casefold() == value.casefold() for v, _ in selected[key]):
            selected[key].append((value, value))
    return selected, by_program


@router.get("/administrator/reports", response_class=HTMLResponse, name="administrator_reports")
@router.get("/advisor/reports", response_class=HTMLResponse, name="advisor_reports")
def reports_page(request: Request):
    try:
        actor = _report_actor(request)
    except HTTPException as error:
        if error.status_code == 401:
            return RedirectResponse("/login", status_code=303)
        raise
    options = _options(request)
    result = None
    column_error = options["report_type"] == "custom" and options["columns"] == []
    if request.query_params.get("generate") == "1" and not column_error:
        result = reporting.report(actor, **options)
    available = result["programs"] if result else programs.list_programs(actor)
    choices, choices_by_program = _filter_choices(
        actor, available, options["report_type"], options["program_id"], options["filters"]
    )
    return templates.TemplateResponse(
        request=request,
        name="administrator/reports.html",
        context={
            "role": actor["user_type"],
            "page": request.url.path,
            "types": reporting.REPORT_TYPES,
            "fields": reporting.FIELDS,
            "filter_fields": reporting.FILTER_FIELDS,
            "dimensions": reporting.DIMENSIONS,
            "programs": available,
            "groups": {
                "Application": reporting.SUMMARY, "Applicant and education": reporting.DETAILS,
                "Materials and recommendations": reporting.MATERIALS,
            },
            "default_columns": reporting.SUMMARY,
            "column_error": column_error,
            "choices": choices,
            "choices_by_program": choices_by_program,
            "report_nav": REPORT_NAV,
            "text_filters": TEXT_FILTERS,
            "advanced_filters": [key for key in reporting.FILTER_FIELDS
                                 if key not in {"degree_program", "term", "campus", "status", "decision"}],
            "result": result,
            "query": str(request.query_params),
            **options,
        },
        status_code=422 if column_error else 200,
        headers=NO_STORE,
    )


def sanitize_csv_value(value):
    value = "" if value is None else str(value)
    if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")):
        return "'" + value
    return value


@router.get("/administrator/reports.csv", name="administrator_reports_csv")
@router.get("/advisor/reports.csv", name="advisor_reports_csv")
def reports_csv(request: Request):
    actor = _report_actor(request)
    options = _options(request)
    result = reporting.report(actor, **options)
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    if options["report_type"] == "graphical":
        writer.writerow([reporting.DIMENSIONS[options["dimension"]], "Applications"])
        for label, count in result["chart"].items():
            writer.writerow([sanitize_csv_value(label), count])
    else:
        columns = result["columns"]
        writer.writerow([reporting.FIELDS[key] for key in columns])
        for row in result["rows"]:
            writer.writerow([sanitize_csv_value(row[key]) for key in columns])
    filename = {"current-applicants": "current-degree-applicants",
                "applicant-status": "degree-applicant-status"}.get(options["report_type"], options["report_type"])
    return Response(output.getvalue(), media_type="text/csv", headers={
        **NO_STORE, "Content-Disposition": f'attachment; filename="{filename}.csv"',
    })
