"""Environment settings. Real Keycloak auth is the default; preview is explicit."""
import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

@dataclass
class Settings:
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./.local/shopping.db")
    catalog: str = os.getenv("CATALOG", "synthetic")
    conversation_mode: bool = os.getenv("CONVERSATION_MODE", "false").lower() == "true"
    interpreter: str = os.getenv("INTERPRETER", "rules")
    model_url: str = os.getenv("MODEL_URL", "http://ollama:11434")
    model_name: str = os.getenv("MODEL_NAME", "qwen2.5:3b")
    auth_mode: str = os.getenv("AUTH_MODE", "keycloak")
    issuer: str = os.getenv("OIDC_ISSUER", "http://localhost:8080/realms/safeose")
    oidc_backchannel: str = os.getenv("OIDC_BACKCHANNEL", "http://localhost:8080/realms/safeose")
    client_id: str = "buyer-client"
    audience: str = "shopping-service"
    origin: str = os.getenv("APP_ORIGIN", "http://localhost:8000")
    shopping_url: str = os.getenv("SHOPPING_URL", "http://127.0.0.1:8001/nlip/")
    topology_url: str = os.getenv("TOPOLOGY_URL", "")
    replica_id: str = os.getenv("REPLICA_ID", "A")
    preview_secret: str = os.getenv("PREVIEW_SECRET", "")

    def __post_init__(self):
        if self.auth_mode not in {"keycloak", "preview"}:
            raise ValueError("AUTH_MODE must be keycloak or preview")
        if self.auth_mode == "preview" and len(self.preview_secret) < 32:
            raise ValueError("Preview requires an explicit random PREVIEW_SECRET (32+ chars)")

TRANSACTION_LIMIT_CENTS = 5000

ALICE = "11111111-1111-4111-8111-111111111111"
BOB = "22222222-2222-4222-8222-222222222222"
DEMO_USERS = {"alice": ALICE, "bob": BOB}
