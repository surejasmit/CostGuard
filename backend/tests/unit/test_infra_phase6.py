from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_terraform_modules_and_environments_exist() -> None:
    tf_root = REPO_ROOT / "infra" / "terraform"
    expected_modules = [
        "vpc",
        "kms",
        "ecr",
        "s3",
        "sqs",
        "rds",
        "secrets",
        "eks",
        "iam",
        "ecs_fargate",
        "route53_acm",
        "monitoring",
    ]
    for mod in expected_modules:
        assert (tf_root / "modules" / mod / "main.tf").exists(), f"Missing module: {mod}"

    assert (tf_root / "bootstrap" / "main.tf").exists()
    for env in ("dev", "prod"):
        env_dir = tf_root / "envs" / env
        assert (env_dir / "main.tf").exists()
        assert (env_dir / "variables.tf").exists()
        assert (env_dir / "outputs.tf").exists()
        assert (env_dir / "backend.hcl.example").exists()

    # Check IRSA least-privilege scoping on AssumeRole
    iam_tf = (tf_root / "modules" / "iam" / "main.tf").read_text(encoding="utf-8")
    assert "sts:AssumeRoleWithWebIdentity" in iam_tf
    assert "sts:ExternalId" in iam_tf


def test_helm_chart_and_argocd_yaml_valid() -> None:
    helm_dir = REPO_ROOT / "deploy" / "helm" / "costguard"
    for fname in ("Chart.yaml", "values.yaml", "values-dev.yaml", "values-prod.yaml"):
        parsed = yaml.safe_load((helm_dir / fname).read_text(encoding="utf-8"))
        assert isinstance(parsed, dict)

    prod_vals = yaml.safe_load((helm_dir / "values-prod.yaml").read_text(encoding="utf-8"))
    assert prod_vals["api"]["canary"]["enabled"] is True

    argocd_dir = REPO_ROOT / "deploy" / "argocd"
    for manifest in [
        argocd_dir / "root-app.yaml",
        argocd_dir / "apps" / "costguard-dev.yaml",
        argocd_dir / "apps" / "costguard-prod.yaml",
    ]:
        data = yaml.safe_load(manifest.read_text(encoding="utf-8"))
        assert data["kind"] == "Application"
