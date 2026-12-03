# Access Link Register

[English](#) · [Bahasa Indonesia](.github/README.id.md)

> A secure internal web application for managing and sharing access information across an ICT team.

[Overview](#overview) · [Screenshots](#screenshots) · [Features](#features) · [Security](#security) · [Architecture](#architecture) · [Getting Started](#getting-started)

> [!NOTE]
> ALR was developed for internal use and is published as a portfolio project with the organization's permission. This repository contains no organizational data, credentials, or infrastructure details.

## Overview

**Access Link Register (ALR)** is a centralized system for storing and sharing application URLs, server addresses, network device addresses, and short access guidance for an ICT team.

The application follows three principles:

- **Confidentiality** — sensitive access notes are encrypted at rest.
- **Accountability** — changes, sign-ins, exports, and administrative actions are audited.
- **Efficiency** — familiar SAP-style selection screens, function keys, variants, and ALV tables.

## At a Glance

| Project detail | Value |
|---|---|
| Application type | Internal web application |
| Backend | Python 3.13, Flask 3.1, SQLAlchemy 2.0 |
| Database | PostgreSQL 17 with Redis |
| Frontend | Jinja, Tabler UI, React 19, Vite |
| Security | Argon2id, Fernet, CSRF protection, rate limiting |
| Testing | 780+ automated tests and 9 browser scenarios |

## Screenshots

<details open>
<summary><strong>Dashboards</strong></summary>

<table>
  <tr>
    <td width="50%" align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset=".github/assets/dashboard-admin-dark.png">
        <img src=".github/assets/dashboard-admin-light.png" alt="Administrator dashboard" width="100%">
      </picture>
      <br><strong>Administrator</strong>
    </td>
    <td width="50%" align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset=".github/assets/dashboard-entry-dark.png">
        <img src=".github/assets/dashboard-entry-light.png" alt="User Entry dashboard" width="100%">
      </picture>
      <br><strong>User Entry</strong>
    </td>
  </tr>
  <tr>
    <td align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset=".github/assets/login-dark.png">
        <img src=".github/assets/login-light.png" alt="Two-step sign-in" width="100%">
      </picture>
      <br><strong>Two-step Sign-In</strong>
    </td>
  </tr>
</table>

</details>

<details>
<summary><strong>Link Management</strong></summary>

<table>
  <tr>
    <td width="50%" align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset=".github/assets/links-dark.png">
        <img src=".github/assets/links-light.png" alt="Link list" width="100%">
      </picture>
      <br><strong>Link List</strong>
    </td>
    <td width="50%" align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset=".github/assets/detail-dark.png">
        <img src=".github/assets/detail-light.png" alt="Link detail" width="100%">
      </picture>
      <br><strong>Link Detail</strong>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset=".github/assets/form-dark.png">
        <img src=".github/assets/form-light.png" alt="Create link form" width="100%">
      </picture>
      <br><strong>Create Link</strong>
    </td>
    <td width="50%" align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset=".github/assets/import-dark.png">
        <img src=".github/assets/import-light.png" alt="Excel import" width="100%">
      </picture>
      <br><strong>Excel Import</strong>
    </td>
  </tr>
</table>

</details>

<details>
<summary><strong>Administration and Collaboration</strong></summary>

| Area | Preview |
|---|---|
| User Management | <picture><source media="(prefers-color-scheme: dark)" srcset=".github/assets/users-dark.png"><img src=".github/assets/users-light.png" alt="User management" width="100%"></picture> |
| Category Management | <picture><source media="(prefers-color-scheme: dark)" srcset=".github/assets/categories-dark.png"><img src=".github/assets/categories-light.png" alt="Category management" width="100%"></picture> |
| Link Monitoring | <picture><source media="(prefers-color-scheme: dark)" srcset=".github/assets/monitoring-dark.png"><img src=".github/assets/monitoring-light.png" alt="Link monitoring" width="100%"></picture> |
| Audit Logs | <picture><source media="(prefers-color-scheme: dark)" srcset=".github/assets/audit-dark.png"><img src=".github/assets/audit-light.png" alt="Audit logs" width="100%"></picture> |
| Group Detail | <picture><source media="(prefers-color-scheme: dark)" srcset=".github/assets/group-dark.png"><img src=".github/assets/group-light.png" alt="Group detail" width="100%"></picture> |
| Settings | <picture><source media="(prefers-color-scheme: dark)" srcset=".github/assets/settings-dark.png"><img src=".github/assets/settings-light.png" alt="Settings" width="100%"></picture> |

</details>

## Features

### Link Register

- URL, host/IP with port, or structured guides with custom fields
- Private and public visibility rules
- Hierarchical categories up to four levels
- Encrypted access notes; passwords are never stored in links
- Favorites, archive, history, Excel import, and filtered export
- Attachments for images, PDF, Excel, Word, and text files

### Collaboration

- Email-based group invitations
- Sharing owned or public links
- Per-member restrictions for shared links
- Team activity feeds with repeated actions consolidated
- In-app notifications for invitations and account events

### Administration

- Role-based dashboard and management screens
- Account activation and secure two-step sign-in
- User, category, audit, and bulk-action management
- Dedicated worker for network availability monitoring

### SAP-Style Workflow

- Fixed application toolbar
- Selection screens with wildcard and multiple-value filters
- Saved variants
- ALV-style tables with persistent column layouts
- Status bar and keyboard shortcuts

## Access Control

| Action | User Entry | Administrator |
|---|:---:|:---:|
| Create, edit, and delete own links | ✓ | ✓ |
| Create public links | — | ✓ |
| View public links | ✓ | ✓ |
| View another user's private links | — | — |
| Import and export Excel files | ✓ | ✓ |
| Manage categories | — | ✓ |
| Manage users and audit logs | — | ✓ |
| Run link monitoring | — | ✓ |

Private links remain accessible only to their owner and approved sharing contexts, regardless of administrator role.

## Architecture

<details>
<summary><strong>System Context</strong></summary>

```mermaid
flowchart LR
    Browser -->|HTTPS| Flask
    Flask --> PostgreSQL
    Flask --> Redis
    Flask --> Storage[Attachment Storage]
    Worker[Monitoring Worker] --> PostgreSQL
    Worker -->|HEAD / GET| Targets
    Flask -->|Email| SMTP
```

The web application and monitoring worker run independently and coordinate through PostgreSQL. Long-running checks do not occupy web request workers.

</details>

<details>
<summary><strong>Application Layers</strong></summary>

```mermaid
flowchart TB
    Routes --> Services
    Services --> Security
    Services --> Models
    Models --> PostgreSQL
```

| Module | Responsibility |
|---|---|
| `app/routes/` | HTTP boundaries, request parsing, and redirects |
| `app/services/` | Business rules, transactions, import/export, and auditing |
| `app/security/` | Authorization, rate limiting, validation, and encryption |
| `app/models/` | SQLAlchemy entities and database relationships |
| `frontend/` | React 19 source for the interactive link table |

</details>

<details>
<summary><strong>Core Data Model</strong></summary>

```mermaid
erDiagram
    USER ||--o{ ACCESS_ENTRY : owns
    USER ||--o{ USER_FAVORITE : bookmarks
    USER ||--o{ SELECTION_VARIANT : saves
    CATEGORY ||--o{ CATEGORY : parent
    CATEGORY ||--o{ ACCESS_ENTRY : classifies
    ACCESS_ENTRY ||--o{ ATTACHMENT : has
    GROUP ||--o{ GROUP_MEMBER : contains
    GROUP ||--o{ GROUP_ENTRY : shares
```

</details>

## Security

| Threat | Mitigation |
|---|---|
| Database disclosure | Fernet encryption and Argon2id password hashing |
| Credential brute force | Per-IP/per-email throttling and account lockout |
| Session hijacking | Versioned sessions revoked after password changes |
| Unauthorized access | A shared SQL visibility predicate and 404 responses |
| XSS and CSRF | Input sanitization, CSP, and CSRF tokens |
| Malicious uploads | Signature, macro, archive, and Excel safety checks |
| SSRF | Private, loopback, metadata, and redirect address blocking |
| Audit tampering | Audit records cannot be modified or deleted through the application |

## Quality Assurance

- 731 backend tests
- 6 PostgreSQL concurrency tests
- 46 frontend tests
- 9 browser end-to-end scenarios
- Tests cover normal workflows and misuse, authorization, invalid input, and duplicate submissions

## Project Structure

```text
.
├── app/
│   ├── models/       SQLAlchemy entities
│   ├── routes/       Flask blueprints
│   ├── schemas/      Forms and selection screens
│   ├── security/     Access and input protections
│   ├── services/     Business rules and integrations
│   ├── static/       Styles, scripts, and React build
│   └── templates/    Jinja templates
├── frontend/         React 19 source
├── migrations/       Alembic migrations
├── scripts/e2e/      Browser test scenarios
└── tests/            pytest suites
```

## Getting Started

**Prerequisites:** Python 3.13, PostgreSQL 17, and Node.js 24 for frontend development.

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS/Linux
source .venv/bin/activate

pip install -r requirements-dev.txt
cp .env.example .env

python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Configure `SECRET_KEY`, `DATABASE_URL`, and `ENCRYPTION_KEY`, then initialize the application:

```bash
flask --app run db upgrade
flask --app run seed-categories
flask --app run create-admin
flask --app run run
```

### Run Tests

```bash
pytest -q
cd frontend && npm ci && npm test
node scripts/e2e/table.mjs
```

## Author

**Mochammad Bisma Prasetya** — [github.com/Masbismaa](https://github.com/Masbismaa)
