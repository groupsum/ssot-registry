import ssot_views


def test_public_import() -> None:
    assert ssot_views.__name__ == "ssot_views"


def test_view_exports_share_the_core_builders() -> None:
    from ssot_registry import graph, reports
    from ssot_registry.graph.workspace import build_workspace_graph
    from ssot_registry.reports.validation_report import ValidationReport
    from ssot_views.graph.workspace import build_workspace_graph as workspace_view
    from ssot_views.reports.validation_report import ValidationReport as ViewReport

    assert ssot_views.build_graph_json is graph.build_graph_json
    assert ssot_views.build_graph_dot is graph.build_graph_dot
    assert ssot_views.build_summary is reports.build_summary
    assert ssot_views.build_validation_report is reports.build_validation_report
    assert ssot_views.build_certification_report is reports.build_certification_report
    assert workspace_view is build_workspace_graph
    assert ViewReport is ValidationReport
