from fastapi.testclient import TestClient


def test_prometheus_metrics_endpoint_exposes_slo_series(client: TestClient) -> None:
    assert client.get("/api/v1/health/live").status_code == 200
    metrics = client.get("/metrics")
    assert metrics.status_code == 200
    body = metrics.text
    assert "http_requests_total" in body
    assert "http_request_duration_seconds" in body
    assert "costguard_scan_duration_seconds" in body
    assert "costguard_remediations_total" in body
