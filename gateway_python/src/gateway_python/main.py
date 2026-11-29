from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, status
from fastapi.responses import JSONResponse
import httpx
import structlog
import uvicorn

from gateway_python.config import Settings, configure_logging, get_settings

from gateway_python.config import configure_logging, get_settings

from gateway_python.token_issuer import create_access_token
from pydantic import BaseModel

from gateway_python.auth import UserContext, _verify_api_key, get_current_user

from gateway_python.routers.iam import router as iam_router

from gateway_python.policy import enforce_model_policy, reload_policies, require_policy


settings = get_settings()
configure_logging(settings.log_level)
logger = structlog.get_logger("gateway_python")


#  JWT Authentication
class TokenRequest(BaseModel):
    api_key: str  # Exchange a valid API key for a short-lived JWT

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manages startup/shutdown of shared gateway resources."""
    logger.info(
        "gateway_starting",
        service=settings.service_name,
        host=settings.host,
        port=settings.port,
    )

    # Shared connection pool for forwarding approved requests to downstream resources
    app.state.http_client = httpx.AsyncClient(
        timeout=httpx.Timeout(settings.upstream_timeout_seconds)
    )
    app.state.ready = True

    try:
        yield
    finally:
        app.state.ready = False
        await app.state.http_client.aclose()
        logger.info("gateway_stopped", service=settings.service_name)


app = FastAPI(
    title="SIEVE Python Gateway",
    version="0.1.0",
    lifespan=lifespan,
)
app.include_router(iam_router)

@app.get("/health", status_code=status.HTTP_200_OK)
async def health():
    """Liveness probe: confirms the gateway process is running."""
    return {"status": "ok", "service": settings.service_name}


@app.get("/ready")
async def ready():
    """Readiness probe: confirms policies, models, and HTTP pools are initialized."""
    if not getattr(app.state, "ready", False):
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "not_ready"},
        )
    return {"status": "ready", "service": settings.service_name}

# -------- Authtication Methods --------
# Protected test endpoint verifying Stage 1 Authentication
@app.get("/v1/whoami", response_model=UserContext)
async def whoami(user: UserContext = Depends(get_current_user)):
    return user

@app.post("/v1/auth/token")
async def issue_token(body: TokenRequest, current_settings: Settings = Depends(get_settings)):
    # Reuse your existing API key check to authenticate the caller first
    user = _verify_api_key(body.api_key, current_settings)
    token = create_access_token(
        user_id=user.user_id,
        roles=user.roles,
        tier=user.tier,
        settings=settings,
    )
    return {"access_token": token, "token_type": "bearer"}


# -------- Policy Enforcement Methods --------

class ChatPreviewRequest(BaseModel):
    model: str = "gpt-4o-mini"
    prompt: str


@app.post("/v1/chat/authorize")
async def authorize_chat(
    body: ChatPreviewRequest,
    user: UserContext = Depends(require_policy("chat_completion")),
):
    enforce_model_policy(user, body.model)
    return {"status": "policy_passed", "user_id": user.user_id, "model": body.model}

@app.get("/v1/admin/policy-check")
async def admin_policy_check(user: UserContext = Depends(require_policy("admin_panel"))):
    return {"status": "authorized", "user_id": user.user_id, "roles": user.roles}


@app.post("/v1/admin/policies/reload")
async def reload_policy_files(user: UserContext = Depends(require_policy("admin_panel"))):
    bundle = reload_policies()
    return {"status": "reloaded", "models": list(bundle.models.keys())}

# ---------§

def run() -> None:
    uvicorn.run(
        "gateway_python.main:app",
        host=settings.host,
        port=settings.port,
        log_config=None,  # Let structlog handle all JSON log output
    )





if __name__ == "__main__":
    run()