# skill-govern

An AI skill governance platform manages how reusable AI skills, tools, and agent capabilities are created, approved, versioned, accessed, and audited across teams and AI assistants. 

Core Functions
 Skill Lifecycle & Versioning: Track who created a skill, which version is approved, and where it is deployed across tools.
 Access & Entitlements: Control which users, groups, or agents can use specific skills or tools based on identity and permissions.
 Runtime Guardrails & Approvals: Enforce policies on tool arguments, pause high-risk actions for human approval, and block unauthorized execution.
 Audit Trails: Log skill invocations, approvals, and outcomes to prove compliance and troubleshoot behavior.

## Dashboard

The dashboard uses Django templates and static CSS/JavaScript, so Node.js is not required. It currently uses sample governance data.

On Windows, create a virtual environment and run the development server:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Open `http://127.0.0.1:8000/` in your browser. Register at `/accounts/register/`, then sign in at `/accounts/login/`. Regular users land on the user dashboard. Selecting Admin submits an access request but does not grant privileges; an existing administrator must approve it in Django Admin at `/admin/dashboard/adminaccessrequest/`. After approval, the next sign-in opens `/admin/`. For initial local admin setup, run `python manage.py createsuperuser`.

The sign-in and registration forms use Django authentication; passwords are stored as Django password hashes and are never written to browser storage. The dashboard and Django Admin record login/logout activity and the current display session in `localStorage` (`skillgovern.authEvents` and `skillgovern.currentSession`). This client-side activity is editable and is not an authoritative audit log or an authentication mechanism. Use Django's server-side session and role checks for access control. Configure a production secret key, database, and authentication policy before deployment.

For local workflow testing, create the development demo accounts after migrations:

```powershell
python manage.py create_demo_users
```

Default development credentials:

| Role | Username | Password |
|---|---|---|
| User | `demo_user` | `DemoUser!2026` |
| Admin | `demo_admin` | `DemoAdmin!2026` |

These credentials are for local development only. The command refuses to run when `DEBUG=False` and never changes an existing account's password or permissions. Do not deploy or reuse the demo credentials in production.

## Skill registry

Signed-in users can create skills at `/skills/` with a name, version, description, and `.md`, `.zip`, `.json`, `.yaml`, or `.yml` file (maximum 10 MB). New versions start with approval status **Requested** and appear only to their owner until reviewed. A workspace admin can use `/admin/` to approve a submission or mark it as needing changes. On approval, the user sees approval status **Success**. After approval, add deployment targets in the skill's deployment section in Django Admin; the owner then sees those tools and environments in the registry.

For `.md` files, choose **Preview** in the Skill Registry to open a rendered Markdown modal without leaving the page. The modal links to **Raw** for the original text; the full viewer remains available if JavaScript is unavailable. Rendered HTML is sanitized, and the raw view escapes content as text. Both are restricted to the file owner or an account with the Django skill-view permission. Other supported file types remain download-only.

Uploaded files are stored under `MEDIA_ROOT`. Review and scan uploaded packages before approving or deploying them.
