from ops_brain.tenant.store import InMemoryTenantReportStore, SQLiteTenantReportStore


def test_report_store_isolated_by_tenant():
    store = InMemoryTenantReportStore()

    store.put("tenant-a", "incident-1", {"report_id": "incident-1", "service": "checkout"})
    store.put("tenant-b", "incident-1", {"report_id": "incident-1", "service": "payments"})

    assert store.get("tenant-a", "incident-1")["service"] == "checkout"
    assert store.get("tenant-b", "incident-1")["service"] == "payments"


def test_report_store_denies_cross_tenant_read():
    store = InMemoryTenantReportStore()
    store.put("tenant-a", "incident-1", {"report_id": "incident-1"})

    assert store.get("tenant-b", "incident-1") is None


def test_report_store_lists_only_tenant_reports():
    store = InMemoryTenantReportStore()
    store.put("tenant-a", "incident-1", {"report_id": "incident-1"})
    store.put("tenant-a", "incident-2", {"report_id": "incident-2"})
    store.put("tenant-b", "incident-3", {"report_id": "incident-3"})

    assert store.list_ids("tenant-a") == ["incident-1", "incident-2"]
    assert store.count("tenant-b") == 1


def test_sqlite_report_store_persists_across_instances(tmp_path):
    database = tmp_path / "tenant-reports.db"

    first = SQLiteTenantReportStore(database)
    first.put("tenant-a", "incident-1", {"report_id": "incident-1", "service": "checkout"})

    second = SQLiteTenantReportStore(database)
    report = second.get("tenant-a", "incident-1")

    assert report is not None
    assert report["service"] == "checkout"


def test_sqlite_report_store_is_isolated_by_tenant(tmp_path):
    database = tmp_path / "tenant-reports.db"
    store = SQLiteTenantReportStore(database)

    store.put("tenant-a", "incident-1", {"report_id": "incident-1", "service": "checkout"})

    assert store.get("tenant-b", "incident-1") is None


def test_report_store_delete_is_tenant_scoped():
    store = InMemoryTenantReportStore()
    store.put("tenant-a", "incident-1", {"report_id": "incident-1"})
    store.put("tenant-b", "incident-1", {"report_id": "incident-1"})

    assert store.delete("tenant-a", "incident-1") is True
    assert store.get("tenant-a", "incident-1") is None
    assert store.get("tenant-b", "incident-1") is not None
