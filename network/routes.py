import json
import threading
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from sqlmodel import Session

from database import get_session
from network import service
from templates_config import templates

router = APIRouter(prefix="/network", tags=["network"])


# ── Web UI ────────────────────────────────────────────────────────────────────

@router.get("/", response_class=HTMLResponse)
async def network_index(
    request: Request,
    scanning: Optional[str] = None,
    session: Session = Depends(get_session),
):
    devices = service.get_devices(session)
    last_scan = service.get_last_scan(session)
    alerts = service.get_security_alerts(devices)
    up = sum(1 for d in devices if d.status == "up")
    down = sum(1 for d in devices if d.status == "down")
    high_risk = sum(1 for d in devices if d.risk_level == "high" and d.status == "up")
    return templates.TemplateResponse(request, "network.html", {
        "active": "network",
        "devices": devices,
        "last_scan": last_scan,
        "alerts": alerts,
        "up": up,
        "down": down,
        "high_risk": high_risk,
        "scanning": scanning == "1" or service.is_scan_running(),
    })


@router.post("/scan")
async def trigger_scan(request: Request):
    if not service.is_scan_running():
        t = threading.Thread(target=service.run_scan_background, daemon=True)
        t.start()
    return RedirectResponse("/network/?scanning=1", status_code=303)


@router.post("/device/{device_id}/label", response_class=HTMLResponse)
async def set_device_label(
    request: Request,
    device_id: int,
    session: Session = Depends(get_session),
):
    form = await request.form()
    label = form.get("label", "")
    device = service.update_device_label(session, device_id, label)
    if not device:
        return HTMLResponse("Not found", status_code=404)
    return templates.TemplateResponse(request, "partials/device_label.html", {"device": device})


@router.get("/widget", response_class=HTMLResponse)
async def network_widget(
    request: Request,
    session: Session = Depends(get_session),
):
    """Async-loaded dashboard widget."""
    devices = service.get_devices(session)
    last_scan = service.get_last_scan(session)
    up = sum(1 for d in devices if d.status == "up")
    down = sum(1 for d in devices if d.status == "down")
    high_risk = sum(1 for d in devices if d.risk_level == "high" and d.status == "up")
    return templates.TemplateResponse(request, "partials/network_widget.html", {
        "devices": devices[:6],
        "last_scan": last_scan,
        "up": up,
        "down": down,
        "high_risk": high_risk,
        "scanning": service.is_scan_running(),
    })


# ── JSON API (Android / mobile) ───────────────────────────────────────────────

@router.get("/api/status")
async def api_status(session: Session = Depends(get_session)):
    """Summary for mobile dashboard widget."""
    devices = service.get_devices(session)
    last_scan = service.get_last_scan(session)
    alerts = service.get_security_alerts(devices)
    return JSONResponse({
        "scan_running": service.is_scan_running(),
        "last_scan": last_scan.scanned_at.isoformat() if last_scan else None,
        "hosts_up": sum(1 for d in devices if d.status == "up"),
        "hosts_down": sum(1 for d in devices if d.status == "down"),
        "high_risk_count": sum(1 for d in devices if d.risk_level == "high" and d.status == "up"),
        "alert_count": len(alerts),
    })


@router.get("/api/devices")
async def api_devices(session: Session = Depends(get_session)):
    """Full device list for mobile."""
    devices = service.get_devices(session)
    return JSONResponse([
        {
            "id": d.id,
            "ip": d.ip,
            "hostname": d.hostname,
            "label": d.label,
            "mac": d.mac,
            "vendor": d.vendor,
            "status": d.status,
            "risk_level": d.risk_level,
            "open_ports": json.loads(d.open_ports) if d.open_ports else [],
            "last_seen": d.last_seen.isoformat() if d.last_seen else None,
        }
        for d in devices
    ])


@router.get("/api/alerts")
async def api_alerts(session: Session = Depends(get_session)):
    """Security alerts for mobile."""
    devices = service.get_devices(session)
    alerts = service.get_security_alerts(devices)
    return JSONResponse([
        {
            "ip": a["device"].ip,
            "label": a["device"].label or a["device"].hostname or a["device"].ip,
            "port": a["port"],
            "service": a["service"],
            "level": a["level"],
            "description": a["description"],
        }
        for a in alerts
    ])


@router.post("/api/scan")
async def api_trigger_scan():
    """Trigger a network scan from mobile."""
    if service.is_scan_running():
        return JSONResponse({"status": "already_running"})
    t = threading.Thread(target=service.run_scan_background, daemon=True)
    t.start()
    return JSONResponse({"status": "started"})
