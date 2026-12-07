from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates


router = APIRouter()

templates = Jinja2Templates(directory="frontend/templates")


@router.get(
    "/reference/recommendation",
    response_class=HTMLResponse,
    name="reference_recommendation",
)
async def reference_recommendation(request: Request):

    return templates.TemplateResponse(
        request=request,
        name="reference/recommendation.html",
        context={
            "recommendation_request": None,
            "submission_enabled": False,
        },
    )