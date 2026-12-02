import hmac
from dataclasses import dataclass
from typing import Optional
from fastapi import Header
from app.config.settings import get_settings
from app.core.exceptions import AppError


@dataclass(frozen=True)
class OperatorIdentity:
    actor_type: str
    actor_id: str


def require_operator(
    x_operator_token: Optional[str] = Header(default=None, alias="X-Operator-Token"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
) -> OperatorIdentity:
    settings = get_settings()
    expected = settings.operator_api_token
    if not expected:
        raise AppError(
            "Operator authorization is not configured on the server",
            status_code=401,
            code="UNAUTHORIZED",
        )

    provided = x_operator_token
    if not provided and authorization and authorization.lower().startswith("bearer "):
        provided = authorization[7:].strip()

    if not provided or not hmac.compare_digest(provided, expected):
        raise AppError(
            "Valid operator credentials are required for this operation",
            status_code=401,
            code="UNAUTHORIZED",
        )

    return OperatorIdentity(actor_type="operator", actor_id="demo-operator")
