from datetime import datetime
from typing import Optional
from sqlmodel import SQLModel, Field


class NetworkDevice(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    ip: str = Field(index=True, unique=True)
    hostname: Optional[str] = None
    mac: Optional[str] = None
    vendor: Optional[str] = None
    label: Optional[str] = None
    status: str = "unknown"       # up | down | unknown
    last_seen: Optional[datetime] = None
    first_seen: datetime = Field(default_factory=datetime.utcnow)
    open_ports: Optional[str] = None   # JSON: [{"port":22,"service":"ssh","version":"..."}]
    risk_level: str = "unknown"        # none | low | medium | high
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class NetworkScanLog(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    scanned_at: datetime = Field(default_factory=datetime.utcnow)
    hosts_up: int = 0
    hosts_down: int = 0
    duration_seconds: float = 0.0
    status: str = "completed"     # running | completed | failed
    error: Optional[str] = None
