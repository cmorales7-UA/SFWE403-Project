
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from backend.service import accounts
from frontend.routes.router import router as frontend_router
from backend.routes.api import router as api_router


app = FastAPI(title="UA-GDAS")


ROLE_PATHS = {
    "applicant": "applicant",
    "administrator": "administrator",
    "advisor": "advisor",
    "reviewer": "reviewer",
    "reference": "reference",
    "it-support": "it_support",
}


PUBLIC_PAGES = {
    "/",
    "/login",
    "/create-account",
    "/graduate-degrees",
}


@app.middleware("http")
async def protect_private_routes(request: Request, call_next):

    path = request.url.path.rstrip("/") or "/"
    method = request.method

    if path in PUBLIC_PAGES or path.startswith("/static/"):
        return await call_next(request)

    if method == "POST" and path in {
        "/api/login",
        "/api/users",
    }:
        return await call_next(request)

    if method == "POST" and path == "/logout":
        return await call_next(request)

    if path == "/favicon.ico":
        return await call_next(request)

    try:
        user = accounts.session_user(
            request.cookies.get("gdas_session", "")
        )
    except HTTPException as error:
        if error.status_code != 401:
            raise

        if path.startswith("/api/"):
            return JSONResponse(
                status_code=401,
                content={"detail": "Authentication required"}
            )

        return RedirectResponse(
            url="/login",
            status_code=303
        )

    request.state.user = user

    path_role = path.strip("/").split("/")[0]
    required_role = ROLE_PATHS.get(path_role)

    if required_role and user["user_type"] != required_role:
        return PlainTextResponse(
            "403 Forbidden",
            status_code=403
        )

    return await call_next(request)


app.mount(
    "/static",
    StaticFiles(directory="frontend/static"),
    name="static",
)

app.include_router(frontend_router)
app.include_router(api_router)
