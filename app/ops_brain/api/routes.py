from __future__ import annotations

import uuid
from typing import Any, Dict, List, Optional

try:
    from fastapi import FastAPI, HTTPException
    from fastapi.responses import JSONResponse
    from pydantic import BaseModel
    HAS_FASTAPI = True
except ImportError:
    HAS_FASTAPI = False

_report_store: Dict[str, Dict[str, Any]] = {}


class InvestigateRequest(BaseModel):
    question: str
    top_k: int = 8


class ScanRequest(BaseModel):
    events: List[Dict[str, Any]]
    source: str = "splunk"


class SplunkScanRequest(BaseModel):
    service: Optional[str] = None
    earliest: str = "-15m"


def get_app() -> "FastAPI":
    if not HAS_FASTAPI:
        raise ImportError('pip install "ops-brain[api]" to use the REST API.')

    from ..app import OpsApp

    api    = FastAPI(title="ops-brain", description="SRE AI investigation engine", version="0.5.0")
    _state: Dict[str, Any] = {}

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

    @api.get("/health")
    def health():
        return _ops().health()

    @api.post("/investigate")
    def investigate(req: InvestigateRequest):
        ops    = _ops()
        report = ops.investigate(req.question, top_k=req.top_k)
        rid    = str(uuid.uuid4())
        data   = report.to_dict()
        data["report_id"] = rid
        _report_store[rid] = data
        return JSONResponse(content=data)

    @api.post("/scan")
    def scan(req: ScanRequest):
        ops     = _ops()
        reports = ops.scan(req.events, source=req.source)
        results = []
        for r in reports:
            rid  = str(uuid.uuid4())
            d    = r.to_dict()
            d["report_id"] = rid
            _report_store[rid] = d
            results.append(d)
        return JSONResponse(content={"reports": results, "count": len(results)})

    @api.post("/splunk/scan")
    def splunk_scan(req: SplunkScanRequest):
        ops = _ops()
        events = ops.scan_splunk(service=req.service, earliest=req.earliest)
        return JSONResponse(content={
            "events": events,
            "count": len(events),
            "index": ops.config.splunk.index,
        })

    @api.get("/incidents")
    def list_incidents():
        return JSONResponse(content={"incidents": list(_report_store.keys()), "count": len(_report_store)})

    @api.get("/incident/{report_id}")
    def get_incident(report_id: str):
        if report_id not in _report_store:
            raise HTTPException(status_code=404, detail=f"Report {report_id} not found")
        return JSONResponse(content=_report_store[report_id])

    return api
