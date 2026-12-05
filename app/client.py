"""Buyer-side backend. Browser -> this service -> NLIP -> shopping replica.

Only this service holds access tokens. The browser gets an opaque HttpOnly cookie.
Session memory is intentionally simple: restarting the buyer service signs users out.
Shopping tasks/orders remain durable in the separate database.
"""
import csv
import io
import base64
import hashlib
import secrets
import time
from urllib.parse import urlencode
import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from .config import Settings, ROOT, DEMO_USERS
from .auth import TokenVerifier, preview_token
from .errors import Problem
from .protocol import message, redacted
from nlip_sdk.nlip import NLIP_Message

class SearchInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=1000)
    requestKey: str | None = Field(default=None, min_length=8, max_length=128)

class OrderInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    taskId: str
    offerId: str
    offerVersion: int
    paymentAccount: str
    approvedMaxCents: int
    idempotencyKey: str


def create_app(settings=None, transport=None):
    settings = settings or Settings()
    app = FastAPI(title="SafeOSE buyer-side client")
    @app.middleware("http")
    async def private_responses(request: Request, call_next):
        result = await call_next(request)
        if request.url.path.startswith(('/api/', '/auth/', '/nlip')):
            # Saved requests, order details and credentials must not enter caches.
            result.headers['Cache-Control'] = 'no-store'
        return result

    sessions = {}
    pending_logins = {}
    verifier = TokenVerifier(settings)
    secure_cookie = settings.origin.startswith("https://")

    def cleanup():
        now = time.time()
        for store in (sessions, pending_logins):
            for key in list(store):
                if store[key]["expires"] <= now:
                    del store[key]

    def session_for(request):
        cleanup()
        result = sessions.get(request.cookies.get("buyer_session", ""))
        if not result:
            raise Problem(401, "sign_in_required", "Please sign in to start shopping.")
        return result

    def check_origin(request):
        if request.headers.get("origin") != settings.origin:
            raise Problem(403, "invalid_origin", "This action must come from the shopping UI.")

    def check_csrf(request, session):
        check_origin(request)
        supplied = request.headers.get("x-csrf-token", "")
        if not secrets.compare_digest(supplied, session["csrf"]):
            raise Problem(403, "invalid_csrf", "Reload the page before trying this action.")

    def signed_in(response, request, token, claims, name):
        old = request.cookies.get("buyer_session", "")
        sessions.pop(old, None)
        session_id = secrets.token_urlsafe(32)
        sessions[session_id] = {"token": token, "subject": claims["sub"], "name": name,
                                "csrf": secrets.token_urlsafe(32), "expires": claims["exp"]}
        response.set_cookie("buyer_session", session_id, httponly=True, secure=secure_cookie,
                            samesite="lax", max_age=max(1, int(claims["exp"] - time.time())))
        return response

    async def send_nlip(envelope):
        try:
            async with httpx.AsyncClient(timeout=90, transport=transport) as client:
                result = await client.post(settings.shopping_url, json=envelope.model_dump(mode="json", exclude_none=True))
            result_message = NLIP_Message.model_validate(result.json())
            data = result_message.extract_field_list("structured", "JSON")
            if isinstance(data, list):
                data = data[0] if data else {}
            if not isinstance(data, dict):
                raise ValueError("Expected structured result")
            return JSONResponse(status_code=result.status_code, content={"data": data,
                "reply": result_message.extract_text(),
                "trace": {"request": redacted(envelope), "response": redacted(result_message)}})
        except (httpx.HTTPError, ValueError):
            raise Problem(502, "shopping_unavailable", "The shopping service is unavailable. A purchase may have completed; retry with the same operation key or resume the task.") from None

    @app.exception_handler(Problem)
    async def expected_error(request, error):
        return JSONResponse(status_code=error.status, content={"error": {"code": error.code, "message": error.message}})

    @app.get("/api/me")
    def me(request: Request):
        cleanup()
        session = sessions.get(request.cookies.get("buyer_session", ""))
        return {"authMode": settings.auth_mode, "signedIn": bool(session),
                "name": session["name"] if session else None, "csrf": session["csrf"] if session else None}

    @app.post("/auth/preview/{name}")
    def preview_login(name: str, request: Request):
        check_origin(request)
        if settings.auth_mode != "preview" or name not in DEMO_USERS:
            raise Problem(404, "not_available", "Preview sign-in is disabled.")
        cleanup()
        token = preview_token(DEMO_USERS[name], settings)
        return signed_in(JSONResponse({"ok": True}), request, token, verifier.verify(token), name.title())

    @app.get("/auth/login")
    def login():
        if settings.auth_mode != "keycloak":
            return RedirectResponse("/", status_code=303)
        cleanup()
        state, nonce, pkce_verifier = [secrets.token_urlsafe(32) for _ in range(3)]
        pending_logins[state] = {"nonce": nonce, "verifier": pkce_verifier, "expires": time.time() + 300}
        challenge = base64.urlsafe_b64encode(hashlib.sha256(pkce_verifier.encode()).digest()).decode().rstrip("=")
        params = {"client_id": settings.client_id, "redirect_uri": settings.origin + "/auth/callback",
                  "response_type": "code", "scope": "openid shopping:read shopping:order", "state": state,
                  "nonce": nonce, "code_challenge": challenge, "code_challenge_method": "S256", "prompt": "login"}
        redirect = RedirectResponse(settings.issuer + "/protocol/openid-connect/auth?" + urlencode(params), status_code=303)
        redirect.set_cookie("login_state", state, httponly=True, secure=secure_cookie, samesite="lax", max_age=300, path="/auth")
        return redirect

    @app.get("/auth/callback")
    async def callback(request: Request):
        cleanup()
        state = request.query_params.get("state", "")
        browser_state = request.cookies.get("login_state", "")
        pending = pending_logins.pop(state, None)
        if not pending or not browser_state or not secrets.compare_digest(state, browser_state):
            raise Problem(400, "invalid_login", "Login expired or state did not match. Start sign-in again.")
        if not request.query_params.get("code"):
            raise Problem(400, "login_cancelled", "Sign-in was not completed. Return to the app to try again.")
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                result = await client.post(settings.oidc_backchannel + "/protocol/openid-connect/token", data={
                    "grant_type": "authorization_code", "client_id": settings.client_id,
                    "code": request.query_params["code"], "code_verifier": pending["verifier"],
                    "redirect_uri": settings.origin + "/auth/callback"})
            result.raise_for_status()
            tokens = result.json()
            access_claims = verifier.verify(tokens["access_token"])
            identity_claims = verifier.verify(tokens["id_token"], audience=settings.client_id)
            if identity_claims.get("nonce") != pending["nonce"] or identity_claims["sub"] != access_claims["sub"]:
                raise Problem(401, "invalid_login", "Login identity validation failed.")
            if access_claims["sub"] not in DEMO_USERS.values():
                raise Problem(403, "unknown_shopper", "This identity has no demo shopping account.")
        except (httpx.HTTPError, KeyError, ValueError):
            raise Problem(502, "login_unavailable", "The identity service could not complete sign-in.") from None
        redirect = signed_in(RedirectResponse("/", status_code=303), request, tokens["access_token"],
                             access_claims, next(name.title() for name, subject in DEMO_USERS.items() if subject == access_claims["sub"]))
        redirect.delete_cookie("login_state", path="/auth")
        return redirect

    @app.post("/api/logout")
    def logout(request: Request):
        session = session_for(request)
        check_csrf(request, session)
        sessions.pop(request.cookies.get("buyer_session", ""), None)
        result = JSONResponse({"ok": True})
        result.delete_cookie("buyer_session")
        return result

    @app.post("/api/search")
    async def search(body: SearchInput, request: Request):
        session = session_for(request)
        check_csrf(request, session)
        operation = {'schemaVersion': '1.0', 'api': 'startShopping', 'requestKey': body.requestKey, 'text': body.text} if body.requestKey else None
        return await send_nlip(message(body.text, session["token"], operation=operation))

    @app.post("/api/tasks")
    async def tasks(request: Request):
        session = session_for(request)
        check_csrf(request, session)
        return await send_nlip(message("List my recent tasks.", session["token"], operation={
            "schemaVersion": "1.0", "api": "listTasks"}))

    @app.get("/api/system")
    async def system():
        replicas = []
        if settings.topology_url:
            try:
                async with httpx.AsyncClient(timeout=2) as client:
                    result = await client.get(settings.topology_url)
                    result.raise_for_status()
                rows = csv.DictReader(io.StringIO(result.text.removeprefix("# ")))
                replicas = [{"id": row["svname"], "healthy": row["status"] == "UP"}
                            for row in rows if row["pxname"] == "replicas" and row["svname"] in {"A", "B"}]
            except (httpx.HTTPError, KeyError):
                pass  # Unknown status stays unknown; never show a failed check as healthy.
        return {"auth": settings.auth_mode, "database": "SQLite" if settings.auth_mode == "preview" else "PostgreSQL",
                "balanced": bool(settings.topology_url), "replicas": replicas,
                "catalog": settings.catalog, "interpreter": settings.interpreter, "model": settings.model_name, "conversationMode": settings.conversation_mode}

    @app.get("/api/catalog")
    def catalog():
        from .catalog import catalog_groups
        return {"groups": catalog_groups(), "note": "Listed catalog only; package sizes are shown before approval. USDA produce prices are snapshots. UCI household/personal-care USD prices are illustrative conversions of historical GBP observations."}

    @app.post('/api/conversation/{task_id}')
    async def continue_shopping(task_id: str, request: Request):
        session = session_for(request)
        check_csrf(request, session)
        body = await request.json()
        if not isinstance(body, dict):
            raise Problem(422, 'invalid_message', 'Send a shopping reply.')
        from .schemas import ContinueShopping
        from pydantic import ValidationError
        try:
            operation = ContinueShopping.model_validate({'schemaVersion': '1.0', 'api': 'continueShopping',
                'taskId': task_id, 'expectedRevision': body.get('expectedRevision'),
                'messageKey': body.get('messageKey'), 'text': body.get('text')})
        except ValidationError:
            raise Problem(422, 'invalid_message', 'Send a reply with its current revision and message key.') from None
        return await send_nlip(message(operation.text, session['token'], task_id, operation.model_dump()))

    @app.post('/api/catalog/search')
    async def search_catalog(request: Request):
        session = session_for(request)
        check_csrf(request, session)
        body = await request.json()
        if not isinstance(body, dict): raise Problem(422, 'invalid_query', 'Send a catalog search.')
        return await send_nlip(message('Search the product catalog.', session['token'], operation={
            'schemaVersion': '1.0', 'api': 'searchCatalog', 'query': body.get('query', ''),
            'category': body.get('category'), 'offset': body.get('offset', 0), 'limit': body.get('limit', 20)}))

    @app.post("/api/task/{task_id}")
    async def task(task_id: str, request: Request):
        session = session_for(request)
        check_csrf(request, session)
        return await send_nlip(message("Resume my shopping task.", session["token"], task_id,
                                      {"schemaVersion": "1.0", "api": "getTask", "taskId": task_id}))

    @app.post("/api/decline/{task_id}")
    async def decline(task_id: str, request: Request):
        session = session_for(request)
        check_csrf(request, session)
        return await send_nlip(message("I decline these offers.", session["token"], task_id,
                                      {"schemaVersion": "1.0", "api": "declineOffers", "taskId": task_id}))

    @app.post("/api/order")
    async def order(body: OrderInput, request: Request):
        session = session_for(request)
        check_csrf(request, session)
        operation = {"schemaVersion": "1.0", "api": "placeOrder", "arguments": {
            "taskId": body.taskId, "offerId": body.offerId, "offerVersion": body.offerVersion,
            "paymentAccount": body.paymentAccount, "currency": "USD",
            "approval": {"approved": True, "maxTotalCents": body.approvedMaxCents},
            "idempotencyKey": body.idempotencyKey}}
        # Only the explicit order POST builds a purchase operation; chat text cannot.
        return await send_nlip(message("I explicitly approve this selected offer at the displayed total.",
                                      session["token"], body.taskId, operation))

    dist = ROOT / "frontend/dist"
    if dist.exists():
        app.mount("/", StaticFiles(directory=dist, html=True), name="ui")
    return app

app = create_app()
