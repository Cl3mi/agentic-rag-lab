from pathlib import Path

from kmu_rag.access import AccessPolicy
from kmu_rag.connectors.base import default_connectors
from kmu_rag.settings import get_settings

REPO = Path(__file__).resolve().parents[2]


def test_default_connectors_cover_all_sources():
    names = [c.name for c in default_connectors(get_settings(), AccessPolicy())]
    assert names == ["files", "csv", "sqlite", "imap", "mattermost"]
    prefixes = [c.prefix for c in default_connectors(get_settings(), AccessPolicy())]
    assert prefixes == ["file:", "csv:", "sql:", "mail:", "chat:"]


def test_repo_sources_yaml_manager_only_set():
    p = AccessPolicy.load(REPO / "sources.yaml")
    manager_only = ["file:Report_25.pdf", "sql:staff", "csv:spend_analysis_dataset.csv",
                    "mail:Management/m12-gehaltsrunde", "chat:management/x1-bonus"]
    for sid in manager_only:
        assert p.roles_for(sid) == ["manager"], sid
    for sid in ["file:HRPolicies_ElectricInc.pdf", "sql:product_sales", "csv:retail_sales_dataset.csv",
                "mail:INBOX/m01-betriebsausflug", "chat:general/g1-sommerfest"]:
        assert p.roles_for(sid) == ["manager", "user"], sid
