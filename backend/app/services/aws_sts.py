import logging
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import get_settings
from app.services.kms import _build_boto_session

logger = logging.getLogger(__name__)

IAM_ROLE_ARN_PATTERN = re.compile(
    r"^arn:aws[a-z-]*:iam::(?P<account_id>\d{12}):role/(?P<role_path>.+)$"
)


def extract_account_id_from_arn(role_arn: str) -> str:
    match = IAM_ROLE_ARN_PATTERN.match(role_arn.strip())
    if not match:
        raise ValueError(
            "Invalid IAM Role ARN format. "
            "Expected arn:aws:iam::<12-digit-account-id>:role/<role-name>"
        )
    return match.group("account_id")


def build_launch_stack_url(external_id: str, enable_remediation: bool = False) -> str:
    settings = get_settings()
    params = {
        "templateURL": settings.CFN_TEMPLATE_S3_URL,
        "stackName": settings.CFN_STACK_NAME,
        "param_CostGuardPrincipalArn": settings.COSTGUARD_PLATFORM_PRINCIPAL_ARN,
        "param_ExternalId": external_id,
        "param_EnableRemediationRole": "true" if enable_remediation else "false",
    }
    return (
        f"https://{settings.AWS_REGION}.console.aws.amazon.com/cloudformation/home"
        f"?region={settings.AWS_REGION}#/stacks/create/review?{urlencode(params)}"
    )


@dataclass(frozen=True)
class AssumeRoleVerificationResult:
    success: bool
    assumed_account_id: str | None = None
    assumed_arn: str | None = None
    error_message: str | None = None


def _map_sts_client_error(exc: ClientError, role_arn: str) -> str:
    err = exc.response.get("Error", {})
    code = err.get("Code", "Unknown")
    msg = err.get("Message", "")

    if code == "AccessDenied":
        if "ExternalId" in msg or "external id" in msg.lower():
            return (
                "AccessDenied: ExternalId mismatch in the IAM role trust policy. "
                "Verify sts:ExternalId matches the onboarding External ID."
            )
        return (
            f"AccessDenied assuming role {role_arn}. Verify the role exists, "
            "its trust policy allows CostGuard's IAM principal, and sts:ExternalId matches."
        )
    if code in {"ValidationError", "InvalidIdentityToken", "MalformedPolicyDocument"}:
        return f"Invalid role configuration ({code}): {msg}"
    if code == "RegionDisabledException":
        return "STS is disabled in the configured AWS region."
    return f"AWS STS error ({code}): {msg or 'Unable to assume role.'}"


class AwsStsService:
    """Short-lived cross-account AssumeRole verification and session factory."""

    def __init__(self, sts_client: Any | None = None) -> None:
        if sts_client is not None:
            self._sts = sts_client
        else:
            settings = get_settings()
            kwargs: dict[str, Any] = {"region_name": settings.AWS_REGION}
            if settings.AWS_ENDPOINT_URL:
                kwargs["endpoint_url"] = settings.AWS_ENDPOINT_URL
            self._sts = _build_boto_session().client("sts", **kwargs)

    def assume_role_session(
        self,
        role_arn: str,
        external_id: str,
        session_name: str = "costguard-scan",
        duration_seconds: int = 900,
    ) -> boto3.Session:
        """Assume a cross-account IAM role and return an in-memory short-lived boto3 Session."""
        response = self._sts.assume_role(
            RoleArn=role_arn,
            RoleSessionName=session_name[:64],
            ExternalId=external_id,
            DurationSeconds=duration_seconds,
        )
        creds = response["Credentials"]
        return boto3.Session(
            aws_access_key_id=creds["AccessKeyId"],
            aws_secret_access_key=creds["SecretAccessKey"],
            aws_session_token=creds["SessionToken"],
            region_name=get_settings().AWS_REGION,
        )

    def verify_role(
        self,
        role_arn: str,
        external_id: str,
        session_name: str = "costguard-verify",
    ) -> AssumeRoleVerificationResult:
        try:
            response = self._sts.assume_role(
                RoleArn=role_arn,
                RoleSessionName=session_name[:64],
                ExternalId=external_id,
                DurationSeconds=900,
            )
            creds = response["Credentials"]
            # Use short-lived session credentials only in memory; never log them.
            temp_sts = boto3.client(
                "sts",
                **_build_session_kwargs(
                    access_key=creds["AccessKeyId"],
                    secret_key=creds["SecretAccessKey"],
                    session_token=creds["SessionToken"],
                ),
            )
            identity = temp_sts.get_caller_identity()
            return AssumeRoleVerificationResult(
                success=True,
                assumed_account_id=identity.get("Account"),
                assumed_arn=identity.get("Arn"),
            )
        except ClientError as exc:
            error_message = _map_sts_client_error(exc, role_arn)
            logger.warning("STS AssumeRole verification failed: %s", error_message)
            return AssumeRoleVerificationResult(success=False, error_message=error_message)
        except BotoCoreError as exc:
            logger.warning("STS transport failure during verification: %s", type(exc).__name__)
            return AssumeRoleVerificationResult(
                success=False,
                error_message="Unable to reach AWS STS endpoint. Please retry shortly.",
            )


def _build_session_kwargs(access_key: str, secret_key: str, session_token: str) -> dict[str, Any]:
    settings = get_settings()
    kwargs: dict[str, Any] = {
        "region_name": settings.AWS_REGION,
        "aws_access_key_id": access_key,
        "aws_secret_access_key": secret_key,
        "aws_session_token": session_token,
    }
    if settings.AWS_ENDPOINT_URL:
        kwargs["endpoint_url"] = settings.AWS_ENDPOINT_URL
    return kwargs
