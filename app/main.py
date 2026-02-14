from __future__ import annotations

import secrets
from datetime import date
from typing import Annotated

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from app.auth import admin_and_ms, require_admin
from app.config import settings
from app.db import get_recent_entries, init_db, save_entry
from app.graph_client import GraphClient, make_image_filename, normalize_image_bytes

app = FastAPI(title="WineSnap Web")
app.add_middleware(SessionMiddleware, secret_key=settings.app_secret_key, same_site="lax")
templates = Jinja2Templates(directory="app/templates")
_graph_client: GraphClient | None = None


def get_graph_client() -> GraphClient:
    global _graph_client
    if _graph_client is None:
        try:
            _graph_client = GraphClient()
        except Exception as exc:
            raise HTTPException(
                status_code=500,
                detail=(
                    "Microsoft 설정 오류입니다. .env의 MS_TENANT_ID/MS_CLIENT_ID/MS_CLIENT_SECRET를 확인하세요. "
                    f"원인: {exc}"
                ),
            ) from exc
    return _graph_client


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    if not request.session.get("is_admin"):
        return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "ms_connected": bool(request.session.get("ms_connected")),
            "today": date.today().isoformat(),
        },
    )


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse(request=request, name="login.html", context={"error": ""})


@app.post("/login", response_class=HTMLResponse)
def login(request: Request, password: Annotated[str, Form()]):
    if password != settings.admin_password:
        return templates.TemplateResponse(
            request=request,
            name="login.html",
            context={"error": "비밀번호가 올바르지 않습니다."},
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    request.session["is_admin"] = True
    return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)


@app.post("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)


@app.get("/auth/microsoft/login")
def microsoft_login(request: Request, _: None = Depends(require_admin)):
    state = secrets.token_urlsafe(24)
    request.session["oauth_state"] = state
    auth_url = get_graph_client().build_auth_url(state)
    return RedirectResponse(url=auth_url, status_code=status.HTTP_302_FOUND)


@app.get(settings.ms_redirect_path)
def microsoft_callback(request: Request, code: str = "", state: str = "", error: str = ""):
    if not request.session.get("is_admin"):
        return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)

    if error:
        raise HTTPException(status_code=400, detail=f"Microsoft OAuth error: {error}")

    expected_state = request.session.get("oauth_state")
    if not expected_state or expected_state != state:
        raise HTTPException(status_code=400, detail="OAuth state mismatch")

    result = get_graph_client().acquire_token_by_code(code)
    if "access_token" not in result:
        raise HTTPException(
            status_code=400,
            detail=f"Token exchange failed: {result.get('error_description', result)}",
        )

    request.session["ms_connected"] = True
    request.session.pop("oauth_state", None)
    return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)


@app.get("/api/status")
def api_status(request: Request):
    return {
        "is_admin": bool(request.session.get("is_admin")),
        "ms_connected": bool(request.session.get("ms_connected")),
    }


@app.get("/api/entries")
def api_entries(_: None = Depends(require_admin)):
    return {"items": get_recent_entries(20)}


def _validate_rating(value: float) -> None:
    if value < 1.0 or value > 5.0:
        raise HTTPException(status_code=400, detail="rating must be between 1.0 and 5.0")
    if int(value * 10) % 5 != 0:
        raise HTTPException(status_code=400, detail="rating step must be 0.5")


@app.post("/api/entries", dependencies=[Depends(admin_and_ms)])
async def create_entry(
    wine_name: Annotated[str, Form()],
    photo: UploadFile = File(...),
    rating: Annotated[float, Form()] = 0,
    date_value: Annotated[str, Form(alias="date")] = "",
    situation: Annotated[str, Form()] = "",
    acidity: Annotated[str, Form()] = "",
    body: Annotated[str, Form()] = "",
    tannin: Annotated[str, Form()] = "",
    sweetness: Annotated[str, Form()] = "",
    aroma: Annotated[list[str], Form()] = [],
    notes: Annotated[str, Form()] = "",
):
    wine_name = wine_name.strip()
    if not wine_name:
        raise HTTPException(status_code=400, detail="wine_name is required")

    _validate_rating(rating)

    if not date_value:
        raise HTTPException(status_code=400, detail="date is required")

    raw = await photo.read()
    if not raw:
        raise HTTPException(status_code=400, detail="photo is required")

    try:
        ext, image_bytes, mime = normalize_image_bytes(photo.filename or "", raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    filename = make_image_filename(wine_name, ext)

    graph = get_graph_client()
    graph.ensure_folder("/Wine")
    graph.ensure_folder("/Wine/Images")

    image_path = f"/Wine/Images/{filename}"
    graph.put_file_content(image_path, image_bytes, content_type=mime)

    existing_md = graph.get_file_text("/Wine/WineLog.md")
    aroma_text = ", ".join(aroma) if aroma else ""
    notes_value = notes.strip()

    new_block = (
        f"## {date_value} | {wine_name}\n"
        f"![[Wine/Images/{filename}]]\n\n"
        f"⭐ {rating}\n\n"
        f"**Situation**: {situation}\n"
        f"**Taste**: 산도 {acidity}, 바디 {body}, 탄닌 {tannin}, 당도 {sweetness}\n"
        f"**Aroma**: {aroma_text}\n\n"
        f"**Notes**: {notes_value}\n"
    )

    updated_md = (existing_md.rstrip() + "\n\n" + new_block).strip() + "\n\n"
    graph.put_file_content("/Wine/WineLog.md", updated_md.encode("utf-8"), content_type="text/markdown")

    payload = {
        "wine_name": wine_name,
        "image_filename": filename,
        "rating": rating,
        "date": date_value,
        "situation": situation,
        "acidity": acidity,
        "body": body,
        "tannin": tannin,
        "sweetness": sweetness,
        "aromas": aroma,
        "notes": notes_value,
    }
    save_entry(payload)

    return {"ok": True, "filename": filename}
