import uuid
from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, Field
from app.models.enums import EnvironmentConnectionStatus, EnvironmentType, UserRole


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=256)


class DevSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workspace: Literal["admin", "client"]


class ChangePasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(..., min_length=1, max_length=256)
    new_password: str = Field(..., min_length=8, max_length=256)


class OrganizationBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    org_key: str
    name: str
    is_active: bool


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    display_name: str
    role: UserRole
    is_active: bool
    last_login_at: Optional[datetime]
    created_at: datetime


class AuthMeResponse(BaseModel):
    user: UserResponse
    organizations: list[OrganizationBrief]


class OrganizationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    org_key: str = Field(..., min_length=2, max_length=120, pattern=r"^[a-zA-Z0-9._-]+$")
    name: str = Field(..., min_length=2, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)
    contact_email: Optional[str] = Field(default=None, max_length=255)
    is_active: bool = True


class OrganizationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)
    contact_email: Optional[str] = Field(default=None, max_length=255)
    is_active: Optional[bool] = None


class OrganizationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    org_key: str
    name: str
    description: Optional[str]
    contact_email: Optional[str]
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ClientAdminCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(..., min_length=3, max_length=255)
    display_name: str = Field(..., min_length=2, max_length=150)
    password: str = Field(..., min_length=8, max_length=256)
    is_active: bool = True


class MembershipUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: bool


class MembershipResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    organization_id: uuid.UUID
    email: str
    display_name: str
    role: UserRole
    user_is_active: bool
    membership_is_active: bool
    created_at: datetime


class TargetEnvironmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    environment_key: str = Field(..., min_length=2, max_length=120, pattern=r"^[a-zA-Z0-9._-]+$")
    name: str = Field(..., min_length=2, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)
    environment_type: EnvironmentType = EnvironmentType.DEVELOPMENT
    base_url: Optional[str] = Field(default=None, max_length=512)
    is_active: bool = True


class TargetEnvironmentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)
    environment_type: Optional[EnvironmentType] = None
    base_url: Optional[str] = Field(default=None, max_length=512)
    is_active: Optional[bool] = None


class TargetEnvironmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    environment_key: str
    name: str
    description: Optional[str]
    environment_type: EnvironmentType
    base_url: Optional[str]
    connection_status: EnvironmentConnectionStatus
    is_active: bool
    created_at: datetime
    updated_at: datetime
