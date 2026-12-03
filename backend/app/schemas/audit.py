import uuid
from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict


class AuditEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_type: str
    actor_id: Optional[str]
    action: str
    entity_type: str
    entity_id: Optional[str]
    organization_id: Optional[uuid.UUID]
    incident_id: Optional[uuid.UUID]
    outcome: str
    event_data: dict[str, Any]
    request_id: Optional[str]
    created_at: datetime
