import json
import threading

from fastapi import APIRouter, Depends
from sqlmodel import Session

from api.auth import get_current_user
from database import get_session
from network import service

router = APIRouter(prefix="/api/v1/network", tags=["api-network"])


@router.get("/status")
async def network_status(
    session: Session = Depends(get_session),
    _: str = Depends(get_current_user),
):
    devices = service.get_devices(session)
    last_scan = service.get_last_scan(session)
    alerts = service.get_security_alerts(devices)
    return {
        "scan_running": service.is_scan_running(),
        "last_scan": last_scan.scanned_at.isoformat() if last_scan else None,
        "hosts_up": sum(1 for d in devices if d.status == "up"),
        "hosts_down": sum(1 for d in devices if d.status == "down"),
        "high_risk_count": sum(1 for d in devices if d.risk_level == "high" and d.status == "up"),
        "alert_count": len(alerts),
    }


@router.get("/devices")
async def network_devices(
    session: Session = Depends(get_session),
    _: str = Depends(get_current_user),
):
    devices = service.get_devices(session)
    return [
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
    ]


@router.get("/alerts")
async def network_alerts(
    session: Session = Depends(get_session),
    _: str = Depends(get_current_user),
):
    devices = service.get_devices(session)
    alerts = service.get_security_alerts(devices)
    return [
        {
            "ip": a["device"].ip,
            "label": a["device"].label or a["device"].hostname or a["device"].ip,
            "port": a["port"],
            "service": a["service"],
            "level": a["level"],
            "description": a["description"],
        }
        for a in alerts
    ]


@router.post("/scan")
async def network_scan(
    _: str = Depends(get_current_user),
):
    if service.is_scan_running():
        return {"status": "already_running"}
    t = threading.Thread(target=service.run_scan_background, daemon=True)
    t.start()
    return {"status": "started"}
