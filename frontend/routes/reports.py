import csv
import io

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from backend.service import accounts, programs, reporting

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
    terms = sorted({term for program in available for term in program.get("terms_offered") or []})
    decisions = {
        "recommended": ("Recommend", "Intent to Matriculate"),
        "denied-deferred": ("Deny", "Defer"),
    }.get(options["report_type"], ("Recommend", "Deny", "Defer", "Intent to Matriculate", "Accepted", "Denied"))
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
            "choices": {
                "term": terms, "campus": ("Main", "Online", "Distance"),
                "decision": decisions,
                "status": ("In Process", "Submitted", "Needs Information", "In Review", "Accepted", "Denied", "Intent to Matriculate"),
            },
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
