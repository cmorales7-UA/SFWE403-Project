"""Letter of recommendation storage and access (SRS 9.1.13 and 9.2.8).

Letters are confidential correspondence between the university and the
reference. Applicants can never read them. Administrators, advisors for the
application's program, and reviewers assigned to the application can.
"""
import hashlib
from pathlib import PurePath

from fastapi import HTTPException

from backend.clients import database
from backend.service.security import verify_secret

MAX_LETTER_BYTES = 5 * 1024 * 1024
MAX_TEXT_CHARS = 20000
ALLOWED_EXTENSIONS = {".pdf", ".doc", ".docx"}

# Magic bytes: PDF, legacy Word (OLE), and docx (zip).
_SIGNATURES = {
    ".pdf": (b"%PDF",),
    ".doc": (b"\xd0\xcf\x11\xe0",),
    ".docx": (b"PK\x03\x04",),
}


def _authenticate_reference(login_name, code):
    """Return the recommendation request matching this login name and code."""
    with database.connect() as db:
        row = db.execute(
            "SELECT * FROM recommendation_requests WHERE login_name=?",
            (login_name.strip(),),
        ).fetchone()
    # Same message for unknown login and wrong code, so logins can't be probed.
    if row is None or not verify_secret(code, row["authorization_code_hash"]):
        raise HTTPException(401, "Invalid login name or authorization code")
    return dict(row)


def submit_letter(login_name, code, method, text, filename, raw):
    request = _authenticate_reference(login_name, code)

    body = None
    stored_name = None
    content = None
    digest = None

    if method == "typed":
        body = (text or "").strip()
        if not body:
            raise HTTPException(422, "Type your recommendation before submitting")
        if len(body) > MAX_TEXT_CHARS:
            raise HTTPException(422, "Typed recommendation is too long")
    else:
        if not filename or not raw:
            raise HTTPException(422, "Choose a recommendation file to upload")
        stored_name = PurePath(filename.replace("\\", "/")).name
        extension = PurePath(stored_name).suffix.lower()
        if extension not in ALLOWED_EXTENSIONS:
            raise HTTPException(422, "Upload a PDF, DOC, or DOCX file")
        if len(raw) > MAX_LETTER_BYTES:
            raise HTTPException(413, "Recommendation file must be smaller than 5 MB")
        if not raw.startswith(_SIGNATURES[extension]):
            raise HTTPException(422, "File contents do not match its extension")
        content = raw
        digest = hashlib.sha256(raw).hexdigest()

    try:
        with database.connect() as db:
            cursor = db.execute(
                """INSERT INTO recommendation_letters
                   (application_id, request_id, reference_number, reference_name,
                    method, body, filename, content, sha256)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (
                    request["application_id"], request["id"],
                    request["reference_number"], request["recipient_name"],
                    method, body, stored_name, content, digest,
                ),
            )
            letter_id = cursor.lastrowid
    except Exception as error:
        if "UNIQUE" in str(error):
            raise HTTPException(409, "A letter was already submitted for this request")
        raise

    return {"status": "received", "id": letter_id}


def _require_letter_access(application, actor):
    """Administrators, the program's advisors, and assigned reviewers only."""
    role = actor["user_type"]
    if role == "administrator":
        return
    if role == "advisor" and application["program_id"] in actor.get("assigned_program_ids", []):
        return
    if role == "reviewer" and any(
        a["reviewer_id"] == actor["id"]
        for a in database.review_assignments(application_id=application["id"])
    ):
        return
    raise HTTPException(403, "You are not authorized to view recommendation letters")


def _application_or_404(application_id):
    application = database.get_application(application_id)
    if application is None:
        raise HTTPException(404, "Application not found")
    return application


def list_letters(application_id, actor):
    application = _application_or_404(application_id)
    _require_letter_access(application, actor)
    with database.connect() as db:
        rows = db.execute(
            """SELECT id, application_id, reference_number, reference_name,
                      method, body, filename, sha256, submitted_at
               FROM recommendation_letters WHERE application_id=?
               ORDER BY reference_number, id""",
            (application_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_letter_file(application_id, letter_id, actor):
    application = _application_or_404(application_id)
    _require_letter_access(application, actor)
    with database.connect() as db:
        row = db.execute(
            "SELECT filename, content FROM recommendation_letters WHERE id=? AND application_id=?",
            (letter_id, application_id),
        ).fetchone()
    if row is None or row["content"] is None:
        raise HTTPException(404, "No uploaded file for this letter")
    return row["filename"], row["content"]
