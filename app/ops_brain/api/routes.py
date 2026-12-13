from __future__ import annotations

import os
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from fastapi import Depends, FastAPI, HTTPException
    from fastapi.responses import FileResponse, JSONResponse
    from pydantic import BaseModel
    HAS_FASTAPI = True
except ImportError:
    HAS_FASTAPI = False

from ..tenant import InMemoryTenantReportStore

_report_store = InMemoryTenantReportStore()


class InvestigateRequest(BaseModel):
    question: str
    top_k: int = 8


class ScanRequest(BaseModel):
    events: List[Dict[str, Any]]
    source: str = "splunk"


class SplunkScanRequest(BaseModel):
    service: Optional[str] = None
    earliest: str = "-15m"


def get_app(report_store: Any = None) -> "FastAPI":
    if not HAS_FASTAPI:
        raise ImportError('pip install "ops-brain[api]" to use the REST API.')

    from ..app import OpsApp
    from ..dashboard import dashboard_activity, dashboard_incidents, dashboard_summary
    from bedrock_core import ExecutionBudget, ExecutionContext
    from ..tenant.context import get_tenant_context
    from ..tenant.store import SQLiteTenantReportStore

    api = FastAPI(title="ops-brain", description="SRE AI investigation engine", version="0.5.0")
    static_dir = Path(__file__).resolve().parent.parent / "dashboard" / "static"
    _state: Dict[str, Any] = {}
    report_database = os.environ.get("OPS_BRAIN_REPORT_DB")
    tenant_store = report_store or (
        SQLiteTenantReportStore(report_database)
        if report_database
        else _report_store
    )

    def _ops() -> OpsApp:
        if "app" not in _state:
            import asyncio
            ops = OpsApp()
            try:
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    import concurrent.futures
                    with concurrent.futures.ThreadPoolExecutor() as pool:
                        pool.submit(asyncio.run, ops.startup()).result()
                else:
                    loop.run_until_complete(ops.startup())
            except RuntimeError:
                asyncio.run(ops.startup())
            _state["app"] = ops
        return _state["app"]

    @api.get("/dashboard")
    def dashboard():
        return FileResponse(static_dir / "index.html")

    @api.get("/dashboard/styles.css")
    def dashboard_styles():
        return FileResponse(static_dir / "styles.css", media_type="text/css")

    @api.get("/dashboard/app.js")
    def dashboard_script():
        return FileResponse(static_dir / "app.js", media_type="text/javascript")

    @api.get("/api/dashboard/summary")
    def dashboard_summary_api():
        return JSONResponse(content=dashboard_summary())

    @api.get("/api/dashboard/incidents")
    def dashboard_incidents_api():
        return JSONResponse(content=dashboard_incidents())

    @api.get("/api/dashboard/activity")
    def dashboard_activity_api():
        return JSONResponse(content=dashboard_activity())

    @api.get("/health")
    def health():
        return _ops().health()

    @api.post("/investigate")
    def investigate(req: InvestigateRequest, tenant=Depends(get_tenant_context)):
        ops    = _ops()
        investigation_id = str(uuid.uuid4())
        context = ExecutionContext(tenant.tenant_id, investigation_id, ExecutionBudget())
        report = ops.investigate(
            req.question,
            top_k=req.top_k,
            tenant_id=tenant.tenant_id,
            execution_context=context,
        )
        rid    = str(uuid.uuid4())
        data   = report.to_dict()
        data["report_id"] = rid
        data["tenant_id"] = tenant.tenant_id
        tenant_store.put(tenant.tenant_id, rid, data)
        return JSONResponse(content=data)

    @api.post("/scan")
    def scan(req: ScanRequest, tenant=Depends(get_tenant_context)):
        ops     = _ops()
        investigation_id = str(uuid.uuid4())
        context = ExecutionContext(tenant.tenant_id, investigation_id, ExecutionBudget())
        reports = ops.scan(
            req.events,
            source=req.source,
            tenant_id=tenant.tenant_id,
            execution_context=context,
        )
        results = []
        for r in reports:
            rid  = str(uuid.uuid4())
            d    = r.to_dict()
            d["report_id"] = rid
            d["tenant_id"] = tenant.tenant_id
            tenant_store.put(tenant.tenant_id, rid, d)
            results.append(d)
        return JSONResponse(content={"reports": results, "count": len(results)})

    @api.post("/splunk/scan")
    def splunk_scan(req: SplunkScanRequest, tenant=Depends(get_tenant_context)):
        ops = _ops()
        investigation_id = str(uuid.uuid4())
        context = ExecutionContext(tenant.tenant_id, investigation_id, ExecutionBudget())
        events = ops.scan_splunk(
            service=req.service,
            earliest=req.earliest,
            tenant_id=tenant.tenant_id,
            execution_context=context,
        )
        return JSONResponse(content={
            "events": events,
            "count": len(events),
            "index": ops.config.splunk.index,
        })

    @api.get("/incidents")
    def list_incidents(tenant=Depends(get_tenant_context)):
        ids = tenant_store.list_ids(tenant.tenant_id)
        return JSONResponse(content={"incidents": ids, "count": len(ids)})

    @api.get("/incident/{report_id}")
    def get_incident(report_id: str, tenant=Depends(get_tenant_context)):
        report = tenant_store.get(tenant.tenant_id, report_id)
        if report is None:
            raise HTTPException(status_code=404, detail=f"Report {report_id} not found")
        return JSONResponse(content=report)

    return api
