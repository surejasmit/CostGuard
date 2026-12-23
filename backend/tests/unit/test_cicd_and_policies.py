from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_github_workflows_include_security_and_gates() -> None:
    cicd_raw = (REPO_ROOT / ".github" / "workflows" / "ci-cd.yml").read_text(encoding="utf-8")
    cicd = yaml.safe_load(cicd_raw)
    assert "jobs" in cicd
    for tool in ("gitleaks", "checkov", "trivy", "pip-audit", "npm audit", "cosign", "cfn-lint"):
        assert tool in cicd_raw, f"Missing security tool in CI/CD: {tool}"

    tf_raw = (REPO_ROOT / ".github" / "workflows" / "terraform.yml").read_text(encoding="utf-8")
    tf = yaml.safe_load(tf_raw)
    assert tf["jobs"]["apply-prod"]["environment"] == "production"


def test_kyverno_policies_and_canary_analysis_valid() -> None:
    policies_path = REPO_ROOT / "deploy" / "policies" / "kyverno-policies.yaml"
    docs = list(yaml.safe_load_all(policies_path.read_text(encoding="utf-8")))
    names = {d["metadata"]["name"] for d in docs}
    assert "costguard-verify-cosign-signature" in names
    assert "costguard-require-non-root" in names
    assert "costguard-require-resources" in names
    assert "costguard-disallow-latest-tag-prod" in names

    argo_pol = yaml.safe_load(
        (REPO_ROOT / "deploy" / "argocd" / "apps" / "costguard-policies.yaml").read_text(
            encoding="utf-8"
        )
    )
    assert argo_pol["kind"] == "Application"

    analysis_raw = (
        REPO_ROOT / "deploy" / "helm" / "costguard" / "templates" / "analysis-template.yaml"
    ).read_text(encoding="utf-8")
    assert "AnalysisTemplate" in analysis_raw
    assert "http-5xx-rate" in analysis_raw
