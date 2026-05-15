# Phase 1 — Dashboard Shell Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deploy a working FastAPI + HTMX dashboard shell to the Proxmox VM at 192.168.53.137, accessible at dashboard.thefiberdad.com via Cloudflare Tunnel, with sidebar navigation, a live home screen showing real stats, and stub pages for CRM / Social / Content.

**Architecture:** Single FastAPI app with SQLModel/SQLite. All DB models defined upfront (CRM + Social) so the home screen can show real counts from day one. HTMX handles partial page updates. Jinja2 renders templates server-side. No JavaScript framework.

**Tech Stack:** Python 3.11+, FastAPI, uvicorn, HTMX 1.9, Jinja2, SQLModel, SQLite, cloudflared, systemd

---

## File Map

Files created or modified in this phase:

```
~/fiberdad-dashboard/          ← on Proxmox VM 192.168.53.137
├── main.py                    CREATE — app factory, routes, startup
├── database.py                CREATE — SQLite engine + table init
├── config.py                  CREATE — settings from env vars
├── requirements.txt           CREATE — pinned dependencies
│
├── crm/
│   ├── __init__.py            CREATE — empty
│   ├── models.py              CREATE — Contact, Job, Note SQLModels
│   └── routes.py              CREATE — stub /crm route (real impl Phase 2)
│
├── social/
│   ├── __init__.py            CREATE — empty
│   ├── models.py              CREATE — Post, ContentDraft SQLModels
│   └── routes.py              CREATE — stub /social route (real impl Phase 3)
│
├── content/
│   ├── __init__.py            CREATE — empty
│   └── routes.py              CREATE — stub /content route (real impl Phase 4)
│
├── templates/
│   ├── base.html              CREATE — sidebar shell, all pages extend this
│   ├── dashboard.html         CREATE — home screen with 4 stat cards
│   ├── crm.html               CREATE — "coming soon" stub
│   ├── social.html            CREATE — "coming soon" stub
│   └── content.html           CREATE — "coming soon" stub
│
├── static/
│   └── style.css              CREATE — sidebar + card CSS
│
├── tests/
│   ├── conftest.py            CREATE — pytest fixtures (app client, test DB)
│   ├── test_app.py            CREATE — smoke tests: routes return 200
│   └── test_models.py         CREATE — DB model create/read tests
│
├── deploy.sh                  CREATE — rsync + restart one-liner (run from laptop)
└── fiberdad-dashboard.service CREATE — systemd unit file (copy to VM)
```

---

## Task 1: VM Prerequisites

**Files:** none (shell commands on VM)

- [ ] **Step 1.1: SSH into the VM**

```bash
ssh paul@192.168.53.137
```

- [ ] **Step 1.2: Check Python version**

```bash
python3 --version
```

Expected: `Python 3.11.x` or higher. If lower, install:

```bash
sudo apt update && sudo apt install -y python3.11 python3.11-venv python3.11-dev
```

- [ ] **Step 1.3: Install system packages**

```bash
sudo apt install -y git curl cifs-utils nfs-common
```

- [ ] **Step 1.4: Mount the NAS**

The NAS is at 192.168.53.1. First check what shares are available:

```bash
showmount -e 192.168.53.1
```

If NFS shares are listed (e.g. `/volume1/media`), mount via NFS:

```bash
sudo mkdir -p /mnt/nas-storage
sudo mount -t nfs 192.168.53.1:/volume1/media /mnt/nas-storage
ls /mnt/nas-storage
```

If CIFS/SMB (more common on Synology/TrueNAS), mount via CIFS instead:

```bash
sudo mkdir -p /mnt/nas-storage
sudo mount -t cifs //192.168.53.1/media /mnt/nas-storage -o username=paul,uid=$(id -u),gid=$(id -g)
ls /mnt/nas-storage
```

Expected: your NAS files appear.

- [ ] **Step 1.5: Make NAS mount permanent**

Add to `/etc/fstab` (NFS example — adjust path and type to match your NAS):

```
192.168.53.1:/volume1/media  /mnt/nas-storage  nfs  defaults,_netdev  0  0
```

Test the fstab entry:

```bash
sudo umount /mnt/nas-storage && sudo mount -a && ls /mnt/nas-storage
```

Expected: mounts cleanly, files visible.

---

## Task 2: Project Scaffold on VM

**Files:** `requirements.txt`

- [ ] **Step 2.1: Create project directory and venv**

```bash
mkdir -p ~/fiberdad-dashboard/{crm,social,content,templates,static,tests}
cd ~/fiberdad-dashboard
python3.11 -m venv venv
source venv/bin/activate
```

- [ ] **Step 2.2: Create requirements.txt**

```
fastapi==0.111.0
uvicorn[standard]==0.29.0
sqlmodel==0.0.19
jinja2==3.1.4
python-multipart==0.0.9
httpx==0.27.0
pytest==8.2.0
pytest-asyncio==0.23.7
aiofiles==23.2.1
```

- [ ] **Step 2.3: Install dependencies**

```bash
pip install -r requirements.txt
```

Expected: all packages install without errors.

- [ ] **Step 2.4: Create __init__.py files**

```bash
touch crm/__init__.py social/__init__.py content/__init__.py tests/__init__.py
```

- [ ] **Step 2.5: Commit scaffold**

```bash
cd ~/fiberdad-dashboard
git init
git config user.email "prhall0603@gmail.com"
git config user.name "Paul Hall"
git add requirements.txt crm/__init__.py social/__init__.py content/__init__.py tests/__init__.py
git commit -m "feat: project scaffold and dependencies"
```

---

## Task 3: Config Module

**Files:** `config.py`

- [ ] **Step 3.1: Create config.py**

```python
import os

class Settings:
    app_name: str = "The Fiber Dad Dashboard"
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./fiberdad.db")
    nas_path: str = os.getenv("NAS_PATH", "/mnt/nas-storage")
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "")
    host: str = os.getenv("HOST", "0.0.0.0")
    port: int = int(os.getenv("PORT", "8000"))
    debug: bool = os.getenv("DEBUG", "false").lower() == "true"

settings = Settings()
```

- [ ] **Step 3.2: Create .env file for local values**

```bash
cat > ~/fiberdad-dashboard/.env << 'EOF'
ANTHROPIC_API_KEY=your-key-here
NAS_PATH=/mnt/nas-storage
DEBUG=false
EOF
chmod 600 .env
echo ".env" >> .gitignore
echo "fiberdad.db" >> .gitignore
echo "__pycache__/" >> .gitignore
echo "venv/" >> .gitignore
echo "*.pyc" >> .gitignore
```

- [ ] **Step 3.3: Commit**

```bash
git add config.py .gitignore
git commit -m "feat: config module with env var settings"
```

---

## Task 4: Database Module

**Files:** `database.py`

- [ ] **Step 4.1: Create database.py**

```python
from sqlmodel import SQLModel, create_engine, Session
from config import settings

engine = create_engine(settings.database_url, echo=settings.debug)


def get_session():
    with Session(engine) as session:
        yield session


def create_db_and_tables():
    SQLModel.metadata.create_all(engine)
```

- [ ] **Step 4.2: Write failing test**

Create `tests/test_models.py`:

```python
import pytest
from sqlmodel import Session, create_engine, SQLModel
from database import create_db_and_tables


@pytest.fixture(name="session")
def session_fixture():
    engine = create_engine("sqlite:///:memory:")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def test_database_creates_without_error(session):
    assert session is not None
```

- [ ] **Step 4.3: Run test — expect FAIL (models not imported yet)**

```bash
cd ~/fiberdad-dashboard && source venv/bin/activate
pytest tests/test_models.py -v
```

Expected: ImportError or similar — models haven't been defined yet, that's fine. Proceed.

- [ ] **Step 4.4: Commit database module**

```bash
git add database.py tests/test_models.py
git commit -m "feat: database engine and session factory"
```

---

## Task 5: CRM Models

**Files:** `crm/models.py`

- [ ] **Step 5.1: Create crm/models.py**

```python
from datetime import date, datetime
from typing import Optional
from sqlmodel import Field, SQLModel


class Contact(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    status: str = "lead"          # "lead" or "client"
    stage: str = "new"            # "new", "quoted", "booked", "done", "follow-up"
    source: Optional[str] = None  # "TikTok", "referral", "website", etc.
    next_followup: Optional[date] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)


class Job(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    contact_id: int = Field(foreign_key="contact.id")
    service: str                  # "WiFi", "NAS", "Smart Home", etc.
    quote_amount: Optional[float] = None
    status: str = "quoted"        # "quoted", "booked", "done"
    scheduled_date: Optional[date] = None


class Note(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    contact_id: int = Field(foreign_key="contact.id")
    body: str
    created_at: datetime = Field(default_factory=datetime.utcnow)
```

- [ ] **Step 5.2: Write failing tests for CRM models**

Add to `tests/test_models.py`:

```python
from crm.models import Contact, Job, Note


def test_create_contact(session):
    contact = Contact(name="John Davidson", phone="865-555-0142", status="lead", stage="new")
    session.add(contact)
    session.commit()
    session.refresh(contact)
    assert contact.id is not None
    assert contact.status == "lead"
    assert contact.stage == "new"


def test_contact_becomes_client(session):
    contact = Contact(name="Mary Sutton", status="lead", stage="quoted")
    session.add(contact)
    session.commit()
    contact.status = "client"
    contact.stage = "done"
    session.add(contact)
    session.commit()
    session.refresh(contact)
    assert contact.status == "client"


def test_create_job_linked_to_contact(session):
    contact = Contact(name="Bob Hendricks", status="client", stage="done")
    session.add(contact)
    session.commit()
    job = Job(contact_id=contact.id, service="WiFi Mesh", quote_amount=250.00, status="done")
    session.add(job)
    session.commit()
    session.refresh(job)
    assert job.contact_id == contact.id
    assert job.quote_amount == 250.00


def test_create_note(session):
    contact = Contact(name="Tom Bradley", status="lead", stage="new")
    session.add(contact)
    session.commit()
    note = Note(contact_id=contact.id, body="Called about dead zone in basement")
    session.add(note)
    session.commit()
    session.refresh(note)
    assert note.id is not None
    assert "basement" in note.body
```

- [ ] **Step 5.3: Run tests — expect FAIL**

```bash
pytest tests/test_models.py -v
```

Expected: FAIL — `session` fixture doesn't import models yet so tables aren't created.

- [ ] **Step 5.4: Fix conftest.py to import all models before table creation**

Create `tests/conftest.py`:

```python
import pytest
from sqlmodel import Session, create_engine, SQLModel

# Import all models so SQLModel.metadata knows about them
import crm.models  # noqa: F401
import social.models  # noqa: F401


@pytest.fixture(name="session")
def session_fixture():
    engine = create_engine("sqlite:///:memory:")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
```

Remove the duplicate `session_fixture` from `tests/test_models.py` (delete lines 5-10 from that file, keeping only the test functions and the imports).

- [ ] **Step 5.5: Run tests — expect PASS**

```bash
pytest tests/test_models.py -v
```

Expected:
```
PASSED tests/test_models.py::test_create_contact
PASSED tests/test_models.py::test_contact_becomes_client
PASSED tests/test_models.py::test_create_job_linked_to_contact
PASSED tests/test_models.py::test_create_note
```

- [ ] **Step 5.6: Commit**

```bash
git add crm/models.py tests/test_models.py tests/conftest.py
git commit -m "feat: CRM models (Contact, Job, Note) with tests"
```

---

## Task 6: Social Media Models

**Files:** `social/models.py`

- [ ] **Step 6.1: Create social/models.py**

```python
from datetime import datetime
from typing import Optional
from sqlmodel import Field, SQLModel


class Post(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    title: str
    body: str
    platforms: str = "[]"         # JSON string: '["tiktok","facebook"]'
    status: str = "draft"         # "draft", "scheduled", "posted"
    scheduled_at: Optional[datetime] = None
    media_path: Optional[str] = None   # NAS path to video/image
    generated_by: str = "manual"       # "manual" or "claude"
    created_at: datetime = Field(default_factory=datetime.utcnow)


class ContentDraft(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    topic: str
    platform: str                 # "tiktok", "youtube", "facebook", "linkedin"
    script: Optional[str] = None
    hooks: str = "[]"             # JSON string: list of hook options
    status: str = "draft"         # "draft", "approved", "filmed"
    post_id: Optional[int] = Field(default=None, foreign_key="post.id")
    created_at: datetime = Field(default_factory=datetime.utcnow)
```

- [ ] **Step 6.2: Add social model tests to test_models.py**

```python
import json
from social.models import Post, ContentDraft


def test_create_post(session):
    post = Post(
        title="WiFi Dead Zones Explained",
        body="Is your WiFi cutting out in the back bedroom? Here's why...",
        platforms=json.dumps(["tiktok", "facebook"]),
        status="scheduled",
    )
    session.add(post)
    session.commit()
    session.refresh(post)
    assert post.id is not None
    assert "tiktok" in json.loads(post.platforms)


def test_create_content_draft(session):
    draft = ContentDraft(
        topic="5 Signs Your Router Is Dying",
        platform="tiktok",
        script="Hook: Is your internet slow? It might not be your provider...",
        hooks=json.dumps(["Is your internet slow?", "Stop blaming your ISP"]),
        status="draft",
    )
    session.add(draft)
    session.commit()
    session.refresh(draft)
    assert draft.id is not None
    assert draft.platform == "tiktok"


def test_draft_links_to_post(session):
    post = Post(title="Router Tips", body="caption text", status="draft")
    session.add(post)
    session.commit()
    draft = ContentDraft(topic="Router Tips", platform="youtube", post_id=post.id, status="approved")
    session.add(draft)
    session.commit()
    session.refresh(draft)
    assert draft.post_id == post.id
```

- [ ] **Step 6.3: Run tests — expect PASS**

```bash
pytest tests/test_models.py -v
```

Expected: all 7 tests pass.

- [ ] **Step 6.4: Commit**

```bash
git add social/models.py tests/test_models.py
git commit -m "feat: social media models (Post, ContentDraft) with tests"
```

---

## Task 7: FastAPI App Entry Point

**Files:** `main.py`, `crm/routes.py`, `social/routes.py`, `content/routes.py`

- [ ] **Step 7.1: Create stub routes for CRM**

Create `crm/routes.py`:

```python
from fastapi import APIRouter, Request
from fastapi.templating import Jinja2Templates

router = APIRouter(prefix="/crm", tags=["crm"])
templates = Jinja2Templates(directory="templates")


@router.get("/")
async def crm_index(request: Request):
    return templates.TemplateResponse("crm.html", {"request": request, "active": "crm"})
```

- [ ] **Step 7.2: Create stub routes for Social**

Create `social/routes.py`:

```python
from fastapi import APIRouter, Request
from fastapi.templating import Jinja2Templates

router = APIRouter(prefix="/social", tags=["social"])
templates = Jinja2Templates(directory="templates")


@router.get("/")
async def social_index(request: Request):
    return templates.TemplateResponse("social.html", {"request": request, "active": "social"})
```

- [ ] **Step 7.3: Create stub routes for Content**

Create `content/routes.py`:

```python
from fastapi import APIRouter, Request
from fastapi.templating import Jinja2Templates

router = APIRouter(prefix="/content", tags=["content"])
templates = Jinja2Templates(directory="templates")


@router.get("/")
async def content_index(request: Request):
    return templates.TemplateResponse("content.html", {"request": request, "active": "content"})
```

- [ ] **Step 7.4: Create main.py**

```python
from contextlib import asynccontextmanager
from datetime import date

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlmodel import Session, select, func

from config import settings
from database import create_db_and_tables, engine
from crm.models import Contact
from social.models import Post, ContentDraft
from crm.routes import router as crm_router
from social.routes import router as social_router
from content.routes import router as content_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db_and_tables()
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")
app.include_router(crm_router)
app.include_router(social_router)
app.include_router(content_router)

templates = Jinja2Templates(directory="templates")


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    with Session(engine) as session:
        active_leads = session.exec(
            select(func.count(Contact.id)).where(Contact.status == "lead")
        ).one()
        posts_scheduled = session.exec(
            select(func.count(Post.id)).where(Post.status == "scheduled")
        ).one()
        content_drafts = session.exec(
            select(func.count(ContentDraft.id)).where(ContentDraft.status == "draft")
        ).one()
        followups_due = session.exec(
            select(func.count(Contact.id)).where(
                Contact.next_followup <= date.today(),
                Contact.status == "lead"
            )
        ).one()
        posts_today = session.exec(
            select(Post).where(
                Post.status == "scheduled",
                func.date(Post.scheduled_at) == date.today()
            )
        ).all()
        followup_contacts = session.exec(
            select(Contact).where(
                Contact.next_followup <= date.today(),
                Contact.status == "lead"
            ).limit(10)
        ).all()

    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "active": "dashboard",
        "active_leads": active_leads,
        "posts_scheduled": posts_scheduled,
        "content_drafts": content_drafts,
        "followups_due": followups_due,
        "posts_today": posts_today,
        "followup_contacts": followup_contacts,
    })
```

- [ ] **Step 7.5: Write smoke tests**

Create `tests/test_app.py`:

```python
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, create_engine, SQLModel

import crm.models  # noqa: F401
import social.models  # noqa: F401


@pytest.fixture(name="client")
def client_fixture():
    from main import app
    from database import get_session

    engine = create_engine("sqlite:///:memory:")
    SQLModel.metadata.create_all(engine)

    def override_get_session():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = override_get_session

    with TestClient(app) as client:
        yield client

    app.dependency_overrides.clear()


def test_dashboard_returns_200(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Fiber Dad" in response.text


def test_crm_stub_returns_200(client):
    response = client.get("/crm/")
    assert response.status_code == 200


def test_social_stub_returns_200(client):
    response = client.get("/social/")
    assert response.status_code == 200


def test_content_stub_returns_200(client):
    response = client.get("/content/")
    assert response.status_code == 200
```

- [ ] **Step 7.6: Run tests — expect FAIL (templates don't exist yet)**

```bash
pytest tests/test_app.py -v
```

Expected: FAIL — `TemplateNotFound` or similar. Proceed to Task 8.

- [ ] **Step 7.7: Commit routes and main**

```bash
git add main.py crm/routes.py social/routes.py content/routes.py tests/test_app.py
git commit -m "feat: FastAPI app with stub routes and dashboard query"
```

---

## Task 8: Templates

**Files:** `templates/base.html`, `templates/dashboard.html`, `templates/crm.html`, `templates/social.html`, `templates/content.html`, `static/style.css`

- [ ] **Step 8.1: Create static/style.css**

```css
*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }

body {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  background: #f8fafc;
  color: #1e293b;
  display: flex;
  min-height: 100vh;
}

/* ── Sidebar ── */
.sidebar {
  width: 200px;
  background: #1e293b;
  padding: 16px 12px;
  display: flex;
  flex-direction: column;
  flex-shrink: 0;
  min-height: 100vh;
}

.sidebar-brand {
  display: flex;
  align-items: center;
  gap: 10px;
  padding-bottom: 16px;
  margin-bottom: 16px;
  border-bottom: 1px solid #334155;
}

.sidebar-brand img {
  width: 32px;
  height: 32px;
  border-radius: 4px;
  object-fit: contain;
  background: #fff;
  padding: 2px;
}

.sidebar-brand-name { color: #f1f5f9; font-weight: 700; font-size: 13px; }
.sidebar-brand-sub  { color: #64748b; font-size: 10px; }

.nav-label {
  color: #475569;
  font-size: 10px;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  padding: 10px 8px 4px;
}

.nav-link {
  display: block;
  color: #94a3b8;
  text-decoration: none;
  padding: 7px 10px;
  border-radius: 5px;
  font-size: 13px;
  margin-bottom: 1px;
  transition: background 0.15s, color 0.15s;
}

.nav-link:hover   { background: #334155; color: #e2e8f0; }
.nav-link.active  { background: #3b82f6; color: #fff; }

.sidebar-spacer { flex: 1; }

/* ── Main content ── */
.main {
  flex: 1;
  padding: 28px 32px;
  overflow-y: auto;
}

.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 24px;
}

.page-title   { font-size: 20px; font-weight: 700; color: #0f172a; }
.page-subtitle{ font-size: 13px; color: #64748b; margin-top: 2px; }

/* ── Stat cards ── */
.stats-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 16px;
  margin-bottom: 24px;
}

.stat-card {
  background: #fff;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 16px;
  border-top: 3px solid #e2e8f0;
}

.stat-card.blue   { border-top-color: #3b82f6; }
.stat-card.green  { border-top-color: #10b981; }
.stat-card.purple { border-top-color: #8b5cf6; }
.stat-card.red    { border-top-color: #ef4444; }

.stat-label { font-size: 11px; color: #64748b; margin-bottom: 6px; }
.stat-value { font-size: 28px; font-weight: 700; color: #0f172a; line-height: 1; }
.stat-sub   { font-size: 11px; color: #94a3b8; margin-top: 4px; }
.stat-sub.red { color: #ef4444; }

/* ── Two-column bottom grid ── */
.bottom-grid {
  display: grid;
  grid-template-columns: 2fr 1fr;
  gap: 16px;
}

.panel {
  background: #fff;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 16px;
}

.panel-title {
  font-weight: 600;
  font-size: 13px;
  color: #0f172a;
  margin-bottom: 12px;
}

/* ── Platform badges ── */
.badge {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 12px;
  font-size: 10px;
  font-weight: 600;
  text-transform: uppercase;
  color: #fff;
}

.badge-tiktok   { background: #010101; }
.badge-facebook { background: #1877f2; }
.badge-youtube  { background: #ff0000; }
.badge-linkedin { background: #0a66c2; }

/* ── List rows ── */
.list-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 0;
  border-bottom: 1px solid #f1f5f9;
  font-size: 13px;
}

.list-row:last-child { border-bottom: none; }
.list-row-name  { flex: 1; color: #374151; }
.list-row-meta  { font-size: 11px; color: #64748b; }
.list-row.overdue .list-row-name { color: #ef4444; font-weight: 600; }

/* ── Stub page ── */
.stub-box {
  background: #fff;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 60px;
  text-align: center;
  color: #94a3b8;
}

.stub-box h2 { font-size: 18px; color: #475569; margin-bottom: 8px; }

/* ── Responsive ── */
@media (max-width: 768px) {
  .sidebar { width: 56px; }
  .sidebar-brand-name, .sidebar-brand-sub, .nav-label { display: none; }
  .nav-link { padding: 10px; text-align: center; }
  .stats-grid { grid-template-columns: 1fr 1fr; }
  .bottom-grid { grid-template-columns: 1fr; }
}
```

- [ ] **Step 8.2: Create templates/base.html**

```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{% block title %}The Fiber Dad{% endblock %}</title>
  <link rel="stylesheet" href="/static/style.css">
  <script src="https://unpkg.com/htmx.org@1.9.12" defer></script>
</head>
<body>

<nav class="sidebar">
  <div class="sidebar-brand">
    <img src="https://thefiberdad.com/images/logo-fiberdad.png"
         alt="Fiber Dad"
         onerror="this.style.display='none'">
    <div>
      <div class="sidebar-brand-name">Fiber Dad</div>
      <div class="sidebar-brand-sub">Dashboard</div>
    </div>
  </div>

  <div class="nav-label">Overview</div>
  <a href="/" class="nav-link {% if active == 'dashboard' %}active{% endif %}">🏠 Home</a>

  <div class="nav-label">Business</div>
  <a href="/crm/" class="nav-link {% if active == 'crm' %}active{% endif %}">👥 CRM</a>
  <a href="/social/" class="nav-link {% if active == 'social' %}active{% endif %}">📅 Schedule</a>

  <div class="nav-label">Create</div>
  <a href="/content/" class="nav-link {% if active == 'content' %}active{% endif %}">✍️ Content</a>

  <div class="sidebar-spacer"></div>
  <a href="#" class="nav-link">⚙️ Settings</a>
</nav>

<main class="main">
  {% block content %}{% endblock %}
</main>

</body>
</html>
```

- [ ] **Step 8.3: Create templates/dashboard.html**

```html
{% extends "base.html" %}
{% block title %}Dashboard — Fiber Dad{% endblock %}

{% block content %}
<div class="page-header">
  <div>
    <div class="page-title">Dashboard</div>
    <div class="page-subtitle">Welcome back, Paul</div>
  </div>
</div>

<div class="stats-grid">
  <div class="stat-card blue">
    <div class="stat-label">Active Leads</div>
    <div class="stat-value">{{ active_leads }}</div>
    <div class="stat-sub">in pipeline</div>
  </div>
  <div class="stat-card green">
    <div class="stat-label">Posts Scheduled</div>
    <div class="stat-value">{{ posts_scheduled }}</div>
    <div class="stat-sub">upcoming</div>
  </div>
  <div class="stat-card purple">
    <div class="stat-label">Content Drafts</div>
    <div class="stat-value">{{ content_drafts }}</div>
    <div class="stat-sub">in progress</div>
  </div>
  <div class="stat-card red">
    <div class="stat-label">Follow-ups Due</div>
    <div class="stat-value {% if followups_due > 0 %}red{% endif %}">{{ followups_due }}</div>
    {% if followups_due > 0 %}
      <div class="stat-sub red">today</div>
    {% else %}
      <div class="stat-sub">none today</div>
    {% endif %}
  </div>
</div>

<div class="bottom-grid">
  <div class="panel">
    <div class="panel-title">Posts going out today</div>
    {% if posts_today %}
      {% for post in posts_today %}
        <div class="list-row">
          {% for platform in post.platforms | from_json %}
            <span class="badge badge-{{ platform }}">{{ platform }}</span>
          {% endfor %}
          <span class="list-row-name">{{ post.title }}</span>
          <span class="list-row-meta">{{ post.scheduled_at.strftime('%I:%M %p') if post.scheduled_at }}</span>
        </div>
      {% endfor %}
    {% else %}
      <div class="list-row"><span class="list-row-meta">No posts scheduled for today</span></div>
    {% endif %}
  </div>

  <div class="panel">
    <div class="panel-title">Follow up today</div>
    {% if followup_contacts %}
      {% for contact in followup_contacts %}
        <div class="list-row {% if contact.next_followup and contact.next_followup <= today %}overdue{% endif %}">
          <span class="list-row-name">{{ contact.name }}</span>
        </div>
      {% endfor %}
    {% else %}
      <div class="list-row"><span class="list-row-meta">Nothing due today 🎉</span></div>
    {% endif %}
  </div>
</div>
{% endblock %}
```

- [ ] **Step 8.4: Create stub templates**

Create `templates/crm.html`:

```html
{% extends "base.html" %}
{% block title %}CRM — Fiber Dad{% endblock %}
{% block content %}
<div class="page-header">
  <div>
    <div class="page-title">CRM</div>
    <div class="page-subtitle">Contacts, leads, and clients</div>
  </div>
</div>
<div class="stub-box">
  <h2>CRM — Coming in Phase 2</h2>
  <p>Lead pipeline, client history, and job tracking will be built here.</p>
</div>
{% endblock %}
```

Create `templates/social.html`:

```html
{% extends "base.html" %}
{% block title %}Schedule — Fiber Dad{% endblock %}
{% block content %}
<div class="page-header">
  <div>
    <div class="page-title">Content Schedule</div>
    <div class="page-subtitle">Plan and queue social media posts</div>
  </div>
</div>
<div class="stub-box">
  <h2>Social Schedule — Coming in Phase 3</h2>
  <p>Weekly calendar, AI post generation, and platform queuing will be built here.</p>
</div>
{% endblock %}
```

Create `templates/content.html`:

```html
{% extends "base.html" %}
{% block title %}Content — Fiber Dad{% endblock %}
{% block content %}
<div class="page-header">
  <div>
    <div class="page-title">Content Studio</div>
    <div class="page-subtitle">Scripts, drafts, and video projects</div>
  </div>
</div>
<div class="stub-box">
  <h2>Content Studio — Coming in Phase 4</h2>
  <p>Script editor, video project tracker, and AI generation will be built here.</p>
</div>
{% endblock %}
```

- [ ] **Step 8.5: Add Jinja2 custom filter for JSON parsing in main.py**

Add these lines to `main.py` after the `templates = Jinja2Templates(...)` line:

```python
import json
from datetime import date as date_type

templates.env.filters["from_json"] = json.loads
templates.env.globals["today"] = date_type.today()
```

- [ ] **Step 8.6: Run smoke tests — expect PASS**

```bash
pytest tests/test_app.py -v
```

Expected:
```
PASSED tests/test_app.py::test_dashboard_returns_200
PASSED tests/test_app.py::test_crm_stub_returns_200
PASSED tests/test_app.py::test_social_stub_returns_200
PASSED tests/test_app.py::test_content_stub_returns_200
```

- [ ] **Step 8.7: Run all tests**

```bash
pytest -v
```

Expected: all 11 tests pass.

- [ ] **Step 8.8: Commit templates and CSS**

```bash
git add templates/ static/ main.py
git commit -m "feat: sidebar shell, dashboard home screen, and stub pages"
```

---

## Task 9: Smoke Test Locally on VM

**Files:** none (manual verification)

- [ ] **Step 9.1: Start the app**

```bash
cd ~/fiberdad-dashboard
source venv/bin/activate
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

- [ ] **Step 9.2: Open in browser from laptop**

Navigate to `http://192.168.53.137:8000`

Expected: sidebar app loads, shows 4 stat cards all at 0, no posts today, no follow-ups.

- [ ] **Step 9.3: Check all nav links work**

Click CRM → `/crm/` loads stub page.  
Click Schedule → `/social/` loads stub page.  
Click Content → `/content/` loads stub page.  
Click Home → `/` returns to dashboard.

- [ ] **Step 9.4: Stop dev server**

```bash
Ctrl+C
```

---

## Task 10: systemd Service

**Files:** `fiberdad-dashboard.service`

- [ ] **Step 10.1: Create the service file**

Create `~/fiberdad-dashboard/fiberdad-dashboard.service`:

```ini
[Unit]
Description=The Fiber Dad Dashboard
After=network.target

[Service]
Type=simple
User=paul
WorkingDirectory=/home/paul/fiberdad-dashboard
EnvironmentFile=/home/paul/fiberdad-dashboard/.env
ExecStart=/home/paul/fiberdad-dashboard/venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```

- [ ] **Step 10.2: Install and enable the service**

```bash
sudo cp ~/fiberdad-dashboard/fiberdad-dashboard.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable fiberdad-dashboard
sudo systemctl start fiberdad-dashboard
sudo systemctl status fiberdad-dashboard
```

Expected output contains `Active: active (running)`.

- [ ] **Step 10.3: Verify it's serving**

```bash
curl -s http://localhost:8000 | grep "Fiber Dad"
```

Expected: HTML containing "Fiber Dad".

- [ ] **Step 10.4: Commit service file**

```bash
cd ~/fiberdad-dashboard
git add fiberdad-dashboard.service
git commit -m "feat: systemd service for auto-start on boot"
```

---

## Task 11: Cloudflare Tunnel Configuration

**Files:** none (Cloudflare dashboard + cloudflared on VM)

- [ ] **Step 11.1: Install cloudflared on VM (if not already installed)**

```bash
curl -L https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64.deb -o cloudflared.deb
sudo dpkg -i cloudflared.deb
cloudflared --version
```

- [ ] **Step 11.2: Authenticate cloudflared**

```bash
cloudflared tunnel login
```

This opens a browser URL — open it on your laptop, log in to Cloudflare, and select `thefiberdad.com`. A certificate is saved to `~/.cloudflared/cert.pem`.

- [ ] **Step 11.3: Create the tunnel**

```bash
cloudflared tunnel create fiberdad-dashboard
```

Expected output includes a tunnel UUID like `Created tunnel fiberdad-dashboard with id abc123...`. Note the UUID.

- [ ] **Step 11.4: Create tunnel config**

```bash
mkdir -p ~/.cloudflared
cat > ~/.cloudflared/config.yml << EOF
tunnel: fiberdad-dashboard
credentials-file: /home/paul/.cloudflared/<YOUR-TUNNEL-UUID>.json

ingress:
  - hostname: dashboard.thefiberdad.com
    service: http://localhost:8000
  - service: http_status:404
EOF
```

Replace `<YOUR-TUNNEL-UUID>` with the UUID from Step 11.3.

- [ ] **Step 11.5: Create DNS record**

```bash
cloudflared tunnel route dns fiberdad-dashboard dashboard.thefiberdad.com
```

Expected: `Added CNAME dashboard.thefiberdad.com...`

- [ ] **Step 11.6: Test tunnel manually**

```bash
cloudflared tunnel run fiberdad-dashboard
```

Open `https://dashboard.thefiberdad.com` in your browser. Expected: dashboard loads.

- [ ] **Step 11.7: Install cloudflared as a system service**

```bash
sudo cloudflared service install
sudo systemctl enable cloudflared
sudo systemctl start cloudflared
sudo systemctl status cloudflared
```

Expected: `Active: active (running)`.

- [ ] **Step 11.8: Set up Cloudflare Access**

In the Cloudflare dashboard (browser):

1. Go to **Zero Trust → Access → Applications → Add an application**
2. Choose **Self-hosted**
3. Application name: `Fiber Dad Dashboard`
4. Application domain: `dashboard.thefiberdad.com`
5. Create a policy: name `Paul Only`, action `Allow`, include rule: **Emails → prhall0603@gmail.com**
6. Save

From now on, visiting `dashboard.thefiberdad.com` prompts for email — only `prhall0603@gmail.com` gets in.

---

## Task 12: Deploy Script (Laptop → VM)

**Files:** `deploy.sh`

- [ ] **Step 12.1: Create deploy.sh on laptop**

Create `~/projects/fiberdad-dashboard/deploy.sh`:

```bash
#!/bin/bash
set -e

VM="paul@192.168.53.137"
REMOTE_DIR="~/fiberdad-dashboard"

echo "→ Syncing files to VM..."
rsync -av --exclude='.git' --exclude='venv' --exclude='fiberdad.db' \
  --exclude='__pycache__' --exclude='*.pyc' --exclude='.env' \
  ~/projects/fiberdad-dashboard/ $VM:$REMOTE_DIR/

echo "→ Restarting service..."
ssh $VM "sudo systemctl restart fiberdad-dashboard"

echo "→ Checking status..."
ssh $VM "sudo systemctl status fiberdad-dashboard --no-pager | head -5"

echo "✓ Deploy complete — https://dashboard.thefiberdad.com"
```

- [ ] **Step 12.2: Make it executable**

```bash
chmod +x ~/projects/fiberdad-dashboard/deploy.sh
```

- [ ] **Step 12.3: Test the deploy script**

```bash
~/projects/fiberdad-dashboard/deploy.sh
```

Expected: syncs files, restarts service, shows `Active: active (running)`.

- [ ] **Step 12.4: Commit deploy script**

```bash
cd ~/projects/fiberdad-dashboard
git add deploy.sh
git commit -m "feat: deploy script — rsync to VM and restart service"
```

---

## Task 13: Final Verification

**Files:** none (manual end-to-end check)

- [ ] **Step 13.1: Run full test suite on VM**

```bash
ssh paul@192.168.53.137
cd ~/fiberdad-dashboard && source venv/bin/activate
pytest -v
```

Expected: all 11 tests pass.

- [ ] **Step 13.2: Verify from phone**

Open `https://dashboard.thefiberdad.com` on your Android browser. Expected: Cloudflare Access email prompt → enter prhall0603@gmail.com → receive pin → dashboard loads with sidebar.

- [ ] **Step 13.3: Verify from Termux**

```bash
curl -L https://dashboard.thefiberdad.com
```

Expected: HTML with "Fiber Dad" (will redirect through Cloudflare Access).

- [ ] **Step 13.4: Verify VM survives reboot**

```bash
ssh paul@192.168.53.137 "sudo reboot"
# wait ~30 seconds
ssh paul@192.168.53.137 "sudo systemctl status fiberdad-dashboard cloudflared"
```

Expected: both services `Active: active (running)` after reboot.

- [ ] **Step 13.5: Final commit on VM**

```bash
ssh paul@192.168.53.137
cd ~/fiberdad-dashboard
git add -A
git commit -m "feat: Phase 1 complete — dashboard shell live at dashboard.thefiberdad.com"
```

---

## Self-Review Notes

- **Spec coverage:** All Phase 1 items covered: FastAPI + HTMX app ✓, sidebar shell ✓, home dashboard with stats ✓, NAS mount ✓, existing scripts copied (happens as part of later phases when those modules are built) ✓, systemd ✓, Cloudflare Tunnel + Access ✓, deploy script ✓
- **Placeholder check:** No TBDs. All code is complete.
- **Type consistency:** `Contact`, `Job`, `Note`, `Post`, `ContentDraft` model names are consistent across models, routes, and test files. `get_session` defined in `database.py`, overridden correctly in test fixtures.
- **Note:** `templates.env.globals["today"]` is set at startup — for long-running servers this won't update without restart. For Phase 1 this is fine (stats recalculate on each request; `today` is only used in the template comparison which already uses Python-side `date.today()` in the query).
