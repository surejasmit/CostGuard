from pathlib import Path

import pytest
import yaml
from botocore.exceptions import ClientError

from app.services.kms import KmsEncryptionService


class _CfnSafeLoader(yaml.SafeLoader):
    pass


def _cfn_tag_constructor(loader: yaml.SafeLoader, tag_suffix: str, node: yaml.Node):
    if isinstance(node, yaml.ScalarNode):
        return {f"Fn::{tag_suffix}": loader.construct_scalar(node)}
    if isinstance(node, yaml.SequenceNode):
        return {f"Fn::{tag_suffix}": loader.construct_sequence(node)}
    if isinstance(node, yaml.MappingNode):
        return {f"Fn::{tag_suffix}": loader.construct_mapping(node)}
    return None


_CfnSafeLoader.add_multi_constructor("!", _cfn_tag_constructor)


def test_kms_encrypt_decrypt_roundtrip_and_context_binding(aws_mocks: dict[str, object]) -> None:
    kms = KmsEncryptionService(kms_client=aws_mocks["kms"], key_id="alias/costguard-data-key")
    ctx = {"org_id": "org-123", "account_id": "acct-456"}

    ciphertext = kms.encrypt("arn:aws:iam::123456789012:role/CostGuardScanRole", context=ctx)
    assert "CostGuardScanRole" not in ciphertext

    plaintext = kms.decrypt(ciphertext, context=ctx)
    assert plaintext == "arn:aws:iam::123456789012:role/CostGuardScanRole"

    with pytest.raises(ClientError):
        kms.decrypt(ciphertext, context={"org_id": "other-org", "account_id": "acct-456"})


def test_cloudformation_onboarding_template_structure() -> None:
    template_path = (
        Path(__file__).resolve().parents[3]
        / "infra"
        / "cloudformation"
        / "costguard-onboarding.yaml"
    )
    assert template_path.exists()
    data = yaml.load(template_path.read_text(encoding="utf-8"), Loader=_CfnSafeLoader)  # noqa: S506

    params = data["Parameters"]
    assert "CostGuardPrincipalArn" in params
    assert "ExternalId" in params
    assert "EnableRemediationRole" in params

    resources = data["Resources"]
    scan_role = resources["CostGuardScanRole"]["Properties"]
    trust_stmt = scan_role["AssumeRolePolicyDocument"]["Statement"][0]
    assert trust_stmt["Condition"]["StringEquals"]["sts:ExternalId"] == {"Fn::Ref": "ExternalId"}

    # Ensure scan policy grants tag + CloudTrail reads and explicitly denies object/secret reads
    scan_policy_stmts = scan_role["Policies"][0]["PolicyDocument"]["Statement"]
    allow_actions = {
        action
        for stmt in scan_policy_stmts
        if stmt["Effect"] == "Allow"
        for action in stmt["Action"]
    }
    assert "tag:GetResources" in allow_actions
    assert "cloudtrail:LookupEvents" in allow_actions
    assert "ce:GetCostAndUsage" in allow_actions
    deny_stmts = [s for s in scan_policy_stmts if s["Effect"] == "Deny"]
    assert len(deny_stmts) == 1
    assert "s3:GetObject" in deny_stmts[0]["Action"]

    # Ensure remediation role is conditional and also enforces ExternalId
    rem_role = resources["CostGuardRemediationRole"]
    assert rem_role["Condition"] == "CreateRemediationRole"
    rem_trust = rem_role["Properties"]["AssumeRolePolicyDocument"]["Statement"][0]
    assert rem_trust["Condition"]["StringEquals"]["sts:ExternalId"] == {"Fn::Ref": "ExternalId"}
