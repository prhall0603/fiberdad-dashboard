import json
import subprocess
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Optional

from sqlmodel import Session, select

from database import engine
from network.models import NetworkDevice, NetworkScanLog

SUBNET = "192.168.53.0/24"

SCAN_PORTS = "21,22,23,25,53,80,110,111,135,139,443,445,1433,3306,3389,5900,8080,8443,8888"

# port -> (service_name, risk_level, description)
RISKY_PORTS: dict[int, tuple[str, str, str]] = {
    21:   ("FTP",     "high",   "Unencrypted file transfer — disable or replace with SFTP"),
    23:   ("Telnet",  "high",   "Unencrypted remote shell — replace with SSH"),
    25:   ("SMTP",    "medium", "Open mail relay may be exploitable"),
    111:  ("RPC",     "medium", "Remote Procedure Call exposes internal services"),
    135:  ("RPC-MS",  "medium", "Windows RPC often targeted by ransomware"),
    139:  ("NetBIOS", "medium", "Exposes Windows file shares without SMB encryption"),
    445:  ("SMB",     "high",   "SMB vulnerabilities (EternalBlue, WannaCry) — patch & firewall"),
    1433: ("MSSQL",   "high",   "Database port exposed to network"),
    3306: ("MySQL",   "high",   "Database port exposed to network"),
    3389: ("RDP",     "high",   "Remote Desktop — common brute-force target"),
    5900: ("VNC",     "high",   "VNC often uses weak or no passwords"),
}

_scan_running = False


def _parse_nmap_xml(xml_text: str) -> list[dict]:
    """Parse nmap XML output into a list of host dicts."""
    hosts = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return hosts

    for host in root.findall("host"):
        state_el = host.find("status")
        if state_el is None or state_el.get("state") != "up":
            continue

        entry: dict = {"ip": None, "mac": None, "vendor": None, "hostname": None, "ports": []}

        for addr in host.findall("address"):
            atype = addr.get("addrtype", "")
            if atype == "ipv4":
                entry["ip"] = addr.get("addr")
            elif atype == "mac":
                entry["mac"] = addr.get("addr")
                entry["vendor"] = addr.get("vendor")

        hostnames_el = host.find("hostnames")
        if hostnames_el is not None:
            hn = hostnames_el.find("hostname")
            if hn is not None:
                entry["hostname"] = hn.get("name")

        ports_el = host.find("ports")
        if ports_el is not None:
            for port_el in ports_el.findall("port"):
                state = port_el.find("state")
                if state is None or state.get("state") != "open":
                    continue
                portnum = int(port_el.get("portid", 0))
                svc_el = port_el.find("service")
                svc_name = svc_el.get("name", "") if svc_el is not None else ""
                svc_ver = ""
                if svc_el is not None:
                    product = svc_el.get("product", "")
                    version = svc_el.get("version", "")
                    svc_ver = f"{product} {version}".strip()
                entry["ports"].append({"port": portnum, "service": svc_name, "version": svc_ver})

        if entry["ip"]:
            hosts.append(entry)

    return hosts


def _compute_risk(ports: list[dict]) -> str:
    port_nums = {p["port"] for p in ports}
    for pnum in port_nums:
        if pnum in RISKY_PORTS and RISKY_PORTS[pnum][1] == "high":
            return "high"
    for pnum in port_nums:
        if pnum in RISKY_PORTS and RISKY_PORTS[pnum][1] == "medium":
            return "medium"
    if ports:
        return "low"
    return "none"


def run_scan_background():
    """Run a full network scan in a background thread with its own DB session."""
    global _scan_running
    if _scan_running:
        return
    _scan_running = True
    with Session(engine) as session:
        _run_scan(session)
    _scan_running = False


def _run_scan(session: Session):
    start = time.time()
    log = NetworkScanLog(status="running")
    session.add(log)
    session.commit()
    session.refresh(log)

    try:
        result = subprocess.run(
            [
                "nmap", "-sT", "--open",
                "-p", SCAN_PORTS,
                "--host-timeout", "30s",
                "--max-retries", "1",
                "-oX", "-",
                SUBNET,
            ],
            capture_output=True,
            text=True,
            timeout=300,
        )
        hosts = _parse_nmap_xml(result.stdout)
    except subprocess.TimeoutExpired:
        log.status = "failed"
        log.error = "Scan timed out after 5 minutes"
        log.duration_seconds = time.time() - start
        session.add(log)
        session.commit()
        return
    except Exception as exc:
        log.status = "failed"
        log.error = str(exc)
        log.duration_seconds = time.time() - start
        session.add(log)
        session.commit()
        return

    found_ips = {h["ip"] for h in hosts}

    # Mark previously-up devices as down if not seen
    existing = session.exec(select(NetworkDevice)).all()
    for device in existing:
        if device.ip not in found_ips and device.status == "up":
            device.status = "down"
            device.updated_at = datetime.utcnow()
            session.add(device)

    # Upsert discovered hosts
    for h in hosts:
        risk = _compute_risk(h["ports"])
        device = session.exec(
            select(NetworkDevice).where(NetworkDevice.ip == h["ip"])
        ).first()
        if device:
            device.status = "up"
            device.last_seen = datetime.utcnow()
            device.hostname = h["hostname"] or device.hostname
            device.mac = h["mac"] or device.mac
            device.vendor = h["vendor"] or device.vendor
            device.open_ports = json.dumps(h["ports"])
            device.risk_level = risk
            device.updated_at = datetime.utcnow()
        else:
            device = NetworkDevice(
                ip=h["ip"],
                hostname=h["hostname"],
                mac=h["mac"],
                vendor=h["vendor"],
                status="up",
                last_seen=datetime.utcnow(),
                open_ports=json.dumps(h["ports"]),
                risk_level=risk,
            )
        session.add(device)

    session.commit()

    all_devices = session.exec(select(NetworkDevice)).all()
    up_count = sum(1 for d in all_devices if d.status == "up")
    down_count = sum(1 for d in all_devices if d.status == "down")

    log.hosts_up = up_count
    log.hosts_down = down_count
    log.duration_seconds = round(time.time() - start, 1)
    log.status = "completed"
    session.add(log)
    session.commit()


def get_devices(session: Session) -> list[NetworkDevice]:
    devices = session.exec(select(NetworkDevice)).all()
    return sorted(devices, key=lambda d: tuple(int(x) for x in d.ip.split(".")))


def get_device(session: Session, device_id: int) -> Optional[NetworkDevice]:
    return session.get(NetworkDevice, device_id)


def update_device_label(session: Session, device_id: int, label: str) -> Optional[NetworkDevice]:
    device = session.get(NetworkDevice, device_id)
    if device:
        device.label = label.strip() or None
        device.updated_at = datetime.utcnow()
        session.add(device)
        session.commit()
        session.refresh(device)
    return device


def get_last_scan(session: Session) -> Optional[NetworkScanLog]:
    logs = session.exec(
        select(NetworkScanLog)
        .where(NetworkScanLog.status == "completed")
        .order_by(NetworkScanLog.scanned_at.desc())
    ).first()
    return logs


def is_scan_running() -> bool:
    return _scan_running


def get_security_alerts(devices: list[NetworkDevice]) -> list[dict]:
    """Return security findings across all devices."""
    alerts = []
    for device in devices:
        if device.status != "up" or not device.open_ports:
            continue
        ports = json.loads(device.open_ports)
        for p in ports:
            pnum = p["port"]
            if pnum in RISKY_PORTS:
                name, level, desc = RISKY_PORTS[pnum]
                alerts.append({
                    "device": device,
                    "port": pnum,
                    "service": name,
                    "level": level,
                    "description": desc,
                })
    alerts.sort(key=lambda a: ("high", "medium", "low").index(a["level"]))
    return alerts
