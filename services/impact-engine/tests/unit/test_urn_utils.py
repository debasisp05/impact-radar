from impact_engine.urn_utils import platform_of


def test_dataset_urn():
    urn = "urn:li:dataset:(urn:li:dataPlatform:postgres,b2fd91.orders,PROD)"
    assert platform_of(urn) == "postgres"


def test_job_urn_nested_dataflow():
    urn = "urn:li:dataJob:(urn:li:dataFlow:(spark,b2fd91.export_table_orders_to_s3,b2fd91.default),b2fd91.export_table_orders_to_s3)"
    assert platform_of(urn) == "spark"


def test_dashboard_urn():
    urn = "urn:li:dashboard:(tableau,b2fd91.843bf583-900b-f1ba-0532-b5e67a0373dc)"
    assert platform_of(urn) == "tableau"


def test_chart_urn():
    urn = "urn:li:chart:(tableau,b2fd91.89f38fd7-058d-b66a-6db0-4f85f105468a)"
    assert platform_of(urn) == "tableau"


def test_unknown_shape_falls_back_to_empty_string():
    assert platform_of("urn:li:mlModel:some-model") == ""
