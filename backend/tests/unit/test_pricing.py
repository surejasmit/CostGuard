import json
from decimal import Decimal
from unittest.mock import MagicMock

from botocore.exceptions import ClientError

from app.services.pricing import (
    PricingService,
    parse_ondemand_usd_from_product,
    suggest_smaller_instance_type,
)


def _sample_price_list_json(usd: str) -> str:
    return json.dumps(
        {
            "product": {"sku": "TESTSKU123"},
            "terms": {
                "OnDemand": {
                    "TESTSKU123.JRTCKXETXF": {
                        "priceDimensions": {
                            "TESTSKU123.JRTCKXETXF.6YS6EN2CT7": {
                                "unit": "GB-Mo",
                                "pricePerUnit": {"USD": usd},
                            }
                        }
                    }
                }
            },
        }
    )


def test_parse_ondemand_usd_from_product() -> None:
    raw = _sample_price_list_json("0.0800000000")
    assert parse_ondemand_usd_from_product(raw) == Decimal("0.0800000000")
    assert parse_ondemand_usd_from_product("{}") is None


def test_pricing_service_uses_price_list_api_and_caches() -> None:
    mock_client = MagicMock()
    mock_client.get_products.return_value = {"PriceList": [_sample_price_list_json("0.08")]}

    pricing = PricingService(pricing_client=mock_client, cache_ttl_seconds=300)
    cost1 = pricing.estimate_ebs_monthly_cost("us-east-1", "gp3", 100)
    cost2 = pricing.estimate_ebs_monthly_cost("us-east-1", "gp3", 250)

    assert cost1 == Decimal("8.00")
    assert cost2 == Decimal("20.00")
    assert mock_client.get_products.call_count == 1


def test_pricing_service_falls_back_on_api_error() -> None:
    mock_client = MagicMock()
    mock_client.get_products.side_effect = ClientError(
        {"Error": {"Code": "AccessDeniedException", "Message": "Denied"}},
        "GetProducts",
    )

    pricing = PricingService(pricing_client=mock_client)
    assert pricing.estimate_ebs_monthly_cost("us-east-1", "gp2", 100) == Decimal("10.00")
    assert pricing.estimate_eip_monthly_cost("us-east-1") == Decimal("3.65")
    assert pricing.estimate_snapshot_monthly_cost("us-east-1", 40) == Decimal("2.00")


def test_suggest_smaller_instance_type_and_savings() -> None:
    assert suggest_smaller_instance_type("t3.large") == "t3.medium"
    assert suggest_smaller_instance_type("m5.2xlarge") == "m5.xlarge"
    assert suggest_smaller_instance_type("t3.nano") is None
    assert suggest_smaller_instance_type("invalid") is None

    pricing = PricingService(enable_remote_api=False)
    savings, target = pricing.estimate_ec2_rightsizing_savings("us-east-1", "t3.large")
    assert target == "t3.medium"
    assert savings == Decimal("30.37")
