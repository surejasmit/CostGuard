import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.models.aws_account import AccountStatus
from app.services.aws_sts import extract_account_id_from_arn


class OnboardingInitRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255, description="Friendly AWS account label")
    enable_remediation: bool = False


class OnboardingInitResponse(BaseModel):
    account_id: uuid.UUID
    name: str
    external_id: str
    launch_stack_url: str
    template_url: str
    platform_principal_arn: str
    status: AccountStatus


class ConnectAccountRequest(BaseModel):
    role_arn: str = Field(min_length=20, max_length=2048)
    remediation_role_arn: str | None = Field(default=None, max_length=2048)
    name: str | None = Field(default=None, min_length=1, max_length=255)

    @field_validator("role_arn")
    @classmethod
    def validate_role_arn(cls, value: str) -> str:
        extract_account_id_from_arn(value)
        return value.strip()

    @field_validator("remediation_role_arn")
    @classmethod
    def validate_remediation_role_arn(cls, value: str | None) -> str | None:
        if value is None or value.strip() == "":
            return None
        extract_account_id_from_arn(value)
        return value.strip()


class AttachRemediationRoleRequest(BaseModel):
    remediation_role_arn: str = Field(min_length=20, max_length=2048)

    @field_validator("remediation_role_arn")
    @classmethod
    def validate_attach_arn(cls, value: str) -> str:
        extract_account_id_from_arn(value)
        return value.strip()


class RemediationSetupResponse(BaseModel):
    account_id: uuid.UUID
    name: str
    aws_account_id: str | None
    role_arn: str | None
    has_remediation_role: bool
    external_id: str
    launch_stack_url: str
    template_url: str
    platform_principal_arn: str


class AccountResponse(BaseModel):
    id: uuid.UUID
    org_id: uuid.UUID
    name: str
    aws_account_id: str | None
    role_arn: str | None
    has_remediation_role: bool
    status: AccountStatus
    last_error: str | None
    last_verified_at: datetime | None
    created_at: datetime
    updated_at: datetime


class VerifyAccountResponse(BaseModel):
    account_id: uuid.UUID
    status: AccountStatus
    aws_account_id: str | None
    assumed_arn: str | None = None
    remediation_verified: bool | None = None
    error_message: str | None = None
    verified_at: datetime | None = None
