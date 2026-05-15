# The Fiber Dad — Brand Dashboard Design

**Date:** 2026-05-15  
**Sub-project:** 1 of 4 — Dashboard Shell (foundation for CRM, Social, Content)  
**Status:** Approved, ready for implementation planning

---

## Overview

A self-hosted web dashboard for managing The Fiber Dad brand — social media scheduling, CRM (leads → clients), and content creation — accessible from anywhere via Cloudflare Tunnel. Built in Python + FastAPI + HTMX, deployed on a Proxmox VM, and styled as a clean light-theme sidebar app.

---

## Decisions Made

| Decision | Choice | Reason |
|---|---|---|
| Style | Clean & Focused (light, sidebar nav) | Used daily — needs to feel calm, not overwhelming |
| Stack | Python + FastAPI + HTMX | Matches existing Python scripts; no heavy JS framework |
| Hosting | Proxmox VM at 192.168.53.137 | Always-on; alongside website |
| Access | Cloudflare Tunnel + Cloudflare Access | Already in use for website; zero open ports; free auth |
| Auth | Cloudflare Access (email pin / Google) | Zero code required; 5-minute setup |
| Architecture | Wrap & Extend | Existing scripts are solid; wrap them as service modules |
| Social media focus | Content scheduling & queue first | Biggest pain point; plan the week, fill the calendar |
| CRM scope | Full lifecycle (leads + clients unified) | One contact moves from lead → client, no separate tables |

---

## Architecture

### File Structure

```
~/fiberdad-dashboard/          (on Proxmox VM: 192.168.53.137)
├── main.py                    # FastAPI app entry point
├── database.py                # SQLite setup via SQLModel
├── config.py                  # API keys, settings (env vars)
│
├── crm/
│   ├── models.py              # Contact, Job, Note
│   ├── routes.py              # /crm/* HTMX endpoints
│   └── service.py             # wraps lead_generator.py
│
├── social/
│   ├── models.py              # Post, ContentDraft
│   ├── routes.py              # /social/* HTMX endpoints
│   └── service.py             # wraps fiberdad_content_generator.py
│
├── content/
│   ├── models.py              # VideoProject, Draft
│   ├── routes.py              # /content/* HTMX endpoints
│   └── service.py             # wraps video_editor.py
│
├── templates/
│   ├── base.html              # sidebar shell (all pages inherit)
│   ├── dashboard.html         # home overview
│   ├── crm.html
│   ├── social.html
│   └── content.html
│
├── static/                    # CSS, logo
├── fiberdad.db                # SQLite database
└── requirements.txt
```

### Data Flow

```
Browser / Phone / Termux
    → Cloudflare Tunnel (e.g. dashboard.thefiberdad.com — subdomain TBC)
    → Cloudflare Access (auth gate)
    → FastAPI + HTMX on localhost:8000
    → SQLite (fiberdad.db)
    → Existing scripts (content gen, lead gen, video editor)
    → NAS (/mnt/nas-storage — must be mounted on VM, same as laptop)
```

### Existing Scripts as Service Modules

Each existing script becomes the backend of a service module — no rewrite, just a clean wrapper. All three scripts must be present on the VM (copied via rsync as part of Phase 1 setup):

| Existing script (on laptop) | VM location | Wrapped by | Purpose |
|---|---|---|---|
| `~/fiberdad_content_generator.py` | `~/fiberdad-dashboard/social/content_generator.py` | `social/service.py` | Generate post copy, store drafts, queue for scheduling |
| `~/projects/lead_generator/lead_generator.py` | `~/fiberdad-dashboard/crm/lead_generator.py` | `crm/service.py` | Import leads, manage pipeline |
| `~/projects/video_editor/video_editor.py` | `~/fiberdad-dashboard/content/video_editor.py` | `content/service.py` | Track video projects, store outputs on NAS |

---

## Database Schema

### CRM Tables

**Contact**
| Field | Type | Notes |
|---|---|---|
| id | integer PK | |
| name | text | |
| phone | text | |
| email | text | |
| address | text | |
| status | text | `lead` or `client` |
| stage | text | `new`, `quoted`, `booked`, `done`, `follow-up` |
| source | text | TikTok, referral, website, etc. |
| next_followup | date | Drives follow-up alerts on home screen |
| created_at | datetime | |

**Job** (FK → Contact)
| Field | Type | Notes |
|---|---|---|
| id | integer PK | |
| contact_id | FK | |
| service | text | WiFi, NAS, Smart Home, etc. |
| quote_amount | decimal | |
| status | text | `quoted`, `booked`, `done` |
| scheduled_date | date | |

**Note** (FK → Contact)
| Field | Type | Notes |
|---|---|---|
| id | integer PK | |
| contact_id | FK | |
| body | text | Free-form notes from visits/calls |
| created_at | datetime | |

### Social Media Tables

**Post**
| Field | Type | Notes |
|---|---|---|
| id | integer PK | |
| title | text | Internal reference |
| body | text | Caption / post copy |
| platforms | JSON | List: `["tiktok", "facebook", "youtube", "linkedin"]` |
| status | text | `draft`, `scheduled`, `posted` |
| scheduled_at | datetime | When to post |
| media_path | text | NAS path to video/image |
| generated_by | text | `manual` or `claude` |

**ContentDraft** (optionally FK → Post)
| Field | Type | Notes |
|---|---|---|
| id | integer PK | |
| topic | text | |
| platform | text | `tiktok`, `youtube`, `facebook`, `linkedin` |
| script | text | Full video script or caption |
| hooks | JSON | List of opening hook options |
| status | text | `draft`, `approved`, `filmed` |
| post_id | FK (nullable) | Links to Post when scheduled |
| created_at | datetime | |

**Key design decisions:**
- `Contact.status` (`lead` → `client`) handles the full lifecycle in one table — no separate leads/clients tables
- `Post.platforms` is a JSON list — one post targets multiple platforms
- `Post.media_path` references NAS — files stay on NAS, DB holds the pointer
- `ContentDraft → Post` link is optional — scripts can exist before scheduling

---

## UI Layout

### Sidebar Shell (base.html)
- Dark sidebar (`#1e293b`), light main content area (`#f8fafc`)
- Fiber Dad logo + brand name at top of sidebar
- Navigation sections: **Overview** (Home) · **Business** (CRM, Schedule) · **Create** (Content, Videos)
- Active page highlighted in blue
- Settings link at bottom

### Home Dashboard
- 4 stat cards: Active Leads · Posts Scheduled · Content Drafts · Follow-ups Due
- "Posts going out today" list (platform badge + title + time)
- "Follow up today" list (names highlighted red if overdue)

### CRM View
- Pipeline stage tabs: All · New · Quoted · Booked · Follow-up
- Contact table: Name/phone · Service · Stage badge · Follow-up date · View button
- "Add Contact" button (HTMX — slides in a form, no page reload)
- Contact detail page: info + jobs history + notes timeline

### Schedule View (Social Media)
- Weekly calendar grid (Mon–Sun)
- Each day shows scheduled posts as color-coded platform badges
- Empty days show "+ Add" slot
- "Generate with AI" button → calls `social/service.py` → Claude generates draft copy
- "New Post" button for manual entry

### Content View
- Draft list: topic · platform · status badge
- Script viewer/editor inline
- "Generate Script" → Claude API call via `content/service.py`

---

## Deployment

### Infrastructure

```
Internet (phone / laptop / Termux)
    → Cloudflare Tunnel → dashboard.thefiberdad.com
    → Cloudflare Access (email pin auth — prhall0603@gmail.com)
    → Proxmox VM 192.168.53.137
        ├── uvicorn (FastAPI, port 8000)
        ├── cloudflared (tunnel daemon)
        ├── fiberdad-dashboard.service (systemd, auto-restart)
        └── /mnt/nas-storage  (NAS at 192.168.53.1 — mount setup required in Phase 1)
```

### Deploy Workflow (from laptop)

```bash
# Edit on laptop with Claude Code
# Sync to VM
rsync -av ~/projects/fiberdad-dashboard/ paul@192.168.53.137:~/fiberdad-dashboard/

# Restart service
ssh paul@192.168.53.137 "sudo systemctl restart fiberdad-dashboard"

# Or: SSH directly into VM and edit/restart there
ssh paul@192.168.53.137
```

### Claude Code Agent on VM

- SSH into 192.168.53.137 from laptop or Android/Termux
- Claude Code agent runs directly on VM — edits live files, restarts service
- Dashboard exposes a `POST /api/generate` endpoint so HTMX buttons can trigger AI tasks inline
- VM agent can run scheduled tasks: weekly content draft generation, follow-up reminders

---

## Build Order

| Phase | Sub-project | What gets built |
|---|---|---|
| 1 | **Dashboard Shell** | FastAPI app, HTMX base, sidebar, home screen, systemd + cloudflared on VM, NAS mount setup |
| 2 | **CRM** | Contact/Job/Note models, pipeline view, wraps lead_generator.py |
| 3 | **Social Media** | Post/Draft models, weekly calendar, AI generate button, wraps content_generator.py |
| 4 | **Content Studio** | Script editor, video project tracker, wraps video_editor.py |

Each phase is independently shippable — the shell works before CRM is built, CRM works before Social is built, etc.

---

## Out of Scope (this spec)

- Actual social media API posting (scheduling UI is in scope; auto-posting to TikTok/YouTube/Facebook APIs is Phase 3+)
- Mobile-native app (responsive web via Cloudflare Tunnel covers phone access)
- Multi-user support (single-user dashboard, auth handled by Cloudflare Access)
- Analytics / engagement tracking (future sub-project)
