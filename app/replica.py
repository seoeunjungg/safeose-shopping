"""Replica entry point: NLIP in, authenticated shopping rules, NLIP out."""
from contextlib import asynccontextmanager
import anyio
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from nlip_sdk.nlip import NLIP_Message
from nlip_server.server import NLIP_Session
from .config import Settings
from .database import Database
from .seed import seed
from .auth import TokenVerifier
from .errors import Problem
from .shopping import ShoppingService
from .protocol import response, parse_envelope, echo_tokens
from .model import ShoppingInterpreter

class ShoppingSession(NLIP_Session):
    """An SDK session is request-local; the durable conversation is in the DB."""
    def __init__(self, service):
        self.service = service

    async def execute(self, msg):
        return await anyio.to_thread.run_sync(self.service.handle, msg)

    async def correlated_execute(self, msg):
        # SDK 0.1.3 only echoes conversation tokens; the standard requires peer tokens.
        return echo_tokens(msg, await self.execute(msg))


def create_app(settings=None, database=None):
    settings = settings or Settings()
    database = database or Database(settings.database_url)
    from .planner import ShoppingPlanner
    service = ShoppingService(database, TokenVerifier(settings), settings.replica_id, ShoppingInterpreter(settings),
                              ShoppingPlanner(settings) if settings.conversation_mode else None)

    @asynccontextmanager
    async def lifespan(app):
        seed(database, settings.catalog)
        yield

    app = FastAPI(title="SafeOSE shopping replica", lifespan=lifespan)
    @app.middleware("http")
    async def private_responses(request: Request, call_next):
        result = await call_next(request)
        if request.url.path.startswith(('/api/', '/auth/', '/nlip')):
            # Saved requests, order details and credentials must not enter caches.
            result.headers['Cache-Control'] = 'no-store'
        return result

    app.state.service = service
    app.state.database = database

    @app.exception_handler(Problem)
    async def expected_error(request: Request, error: Problem):
        envelope = response(error.message, {"error": {"code": error.code, "message": error.message}, "replica": settings.replica_id})
        return JSONResponse(status_code=error.status, content=envelope.model_dump(mode="json", exclude_none=True))

    @app.exception_handler(RequestValidationError)
    async def invalid_envelope(request, error):
        # FastAPI's default detail can echo invalid input, including a bearer token.
        return JSONResponse(status_code=422, content=response("Invalid NLIP message.", {"error": {"code": "invalid_envelope", "message": "Invalid NLIP message."}}).model_dump(mode="json", exclude_none=True))

    @app.get("/schemas/place-order.json")
    def order_schema():
        from .schemas import PlaceOrder
        return PlaceOrder.model_json_schema()

    @app.get("/health")
    def health():
        from sqlalchemy import text
        with database.sessions() as db:
            db.execute(text("SELECT 1"))
        return {"status": "ok", "replica": settings.replica_id}

    @app.post("/nlip", include_in_schema=False)
    @app.post("/nlip/")
    async def nlip(request: Request):
        try:
            msg = parse_envelope(await request.json())
        except ValueError:
            raise Problem(422, "invalid_envelope", "Invalid NLIP message.") from None
        return await ShoppingSession(service).correlated_execute(msg)

    return app

app = create_app()
