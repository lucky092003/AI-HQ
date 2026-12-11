# AI-HQ

A local control room for AI-assisted software delivery. Give a CTO agent a goal, let specialists work through the requirements, then review the Developer's tested patch before AI-HQ opens a GitHub draft PR.

**Experimental preview for a single local operator.**

```mermaid
flowchart LR
  Goal[Software goal] --> CTO[CTO plan] --> Specialists[Specialist findings]
  Specialists --> Developer[Codex patch and local tests]
  Developer --> Review[Review diff and test output] --> PR[Draft pull request]
```

## Contents

- [Features](#features)
- [Requirements](#requirements)
- [Windows setup](#windows-setup)
- [From a goal to a draft PR](#from-a-goal-to-a-draft-pr)
- [AI providers](#ai-providers)
- [Using AI-HQ](#using-ai-hq)
- [Architecture](#architecture)
- [API](#api)
- [Data and security](#data-and-security)
- [Troubleshooting](#troubleshooting)
- [Development and roadmap](#development-and-roadmap)

## Features

- Multiple company workspaces and ten predefined agent roles.
- Configurable model and instructions per agent.
- Persistent SQLite task queue, results and execution events.
- Goal-driven CTO planning: a validated JSON plan creates one to five specialist analysis tasks.
- Recurring goals with configurable intervals and pause controls.
- Single background worker, Ollama token counts and basic dashboard.
- Experimental Codex and Claude CLI adapters with restricted capabilities.

- One-time software delivery goals. The Developer waits for specialist results, then Codex proposes a patch and AI-HQ runs the configured tests before requesting approval.
- Review the exact commit, diff, and test output in the dashboard. Approval queues a draft PR for that commit.

## Requirements

- Git and Python 3.10 or newer (3.11+ recommended).
- Windows PowerShell or a Python-capable Linux/macOS terminal.
- At least one supported AI provider installed and running/authenticated.
- Sufficient RAM and disk for your chosen local model.
- Internet access for initial dependency/model downloads and hosted AI providers.

## Windows setup

Open PowerShell:

```powershell
git clone https://github.com/lucky092003/AI-HQ.git
cd AI-HQ
python --version
.\start.ps1
```

Open http://127.0.0.1:8765 in your browser. The startup script creates a virtual environment, installs dependencies and starts Uvicorn on loopback only.

If script execution is blocked, use the manual setup below rather than changing system-wide security settings:

```powershell
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
& .\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8765
```

Linux/macOS equivalent:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn app:app --host 127.0.0.1 --port 8765
```

Stop the server with Ctrl+C. To update, stop it, back up the database, run `git pull origin main`, and restart.

## From a goal to a draft PR

Use a GitHub repository you control and start with a small change, such as “Trim leading and trailing whitespace before saving a display name.” The example test command below is for a Python project. Install the repository's test dependencies and configure Git push credentials and an authenticated GitHub CLI session. Install and sign in to Codex. By default, CTO and specialist tasks use Ollama. Start Ollama and pull the configured model, or choose a configured provider under agent settings.

```powershell
$env:AI_HQ_DELIVERY_REPO = 'your-account/your-test-repo'
$env:AI_HQ_DELIVERY_BASE = 'main'
$env:AI_HQ_DELIVERY_TEST = '["python","-m","unittest","discover","-s","tests","-v"]'
.\start.ps1
```

1. Open [the local dashboard](http://127.0.0.1:8765), enter your objective under **Company goals**, and select **Prepare a tested code change for this goal**.
2. Track the CTO and specialist tasks in **Tasks**. The patch starts after all specialist tasks complete. You can retry a failed specialist task from the queue.
3. Select **Review change** to inspect the diff, test output, GitHub destination, and commit. Select **Approve and open draft PR** to publish it.

For a small change that already has clear requirements, submit it directly under **Code delivery**. Both paths use a fresh checkout, the operator's configured test command, and the same review screen. Tests run as the local app user, so use a trusted repository and test command. This preview has one configured delivery repository per server.

## AI providers

### Ollama (default)

Install from https://ollama.com/download and run:

```powershell
ollama pull qwen2.5:3b
ollama list
```

Ensure Ollama is running at http://127.0.0.1:11434. If it is not already running, start `ollama serve` in a separate terminal. Configure an agent's model as `qwen2.5:3b` or another installed model. Local inference does not require a paid API key, but uses your hardware.

### Codex (experimental)

Follow https://developers.openai.com/codex/cli/ for installation and authentication. Verify `codex --version` and authenticate using the CLI's supported login flow. Set a local project directory before starting AI-HQ:

```powershell
$env:AI_HQ_WORKSPACE = "C:\Projects\YourProject"
.\start.ps1
```

Replace the example path with an existing directory. In agent settings, enter exactly `codex` as the model. The adapter invokes `codex exec --sandbox read-only -`. For delivery tasks, AI-HQ runs it against the fresh checkout and applies its proposed diff.

### Claude Code (experimental)

Follow https://code.claude.com/docs/en/setup for installation and authentication. Verify `claude --version`. Set AI_HQ_WORKSPACE as above and enter exactly `claude` in agent settings. The adapter uses print mode with tools disabled; it is not a repository-editing agent.

On Windows, the adapter can launch Codex installed through npm if Node.js and the npm Codex launcher are on PATH. For other installations, set `AI_HQ_CODEX_EXECUTABLE` or `AI_HQ_CLAUDE_EXECUTABLE` to a native executable. Provider accounts, usage limits and charges apply independently of AI-HQ.

### Environment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| AI_HQ_MODEL | qwen2.5:3b | Model used when seeding new agent records |
| AI_HQ_WORKSPACE | unset | Existing local directory for CLI adapters |

Set variables in the same terminal before starting the server. Existing agent configurations are stored in SQLite and are not overwritten by changing the default model. The application does not automatically load .env files.

## Using AI-HQ

1. Create a company using **New company**.
2. Select it from the workspace dropdown.
3. Configure specialist agents and the CTO with an available provider.
4. Submit a manual task to test provider connectivity.
5. Under **Company goals**, enter an objective such as "Produce a QA and security review plan for a home services marketplace."
6. Use interval 0 for a one-time goal or 240 for a four-hour recurrence. Recurring intervals must be 15–43200 minutes.
7. Inspect the generated tasks, results and activity logs. Pause recurrence when no longer needed.

The CTO must return a JSON array containing one to five objects with agent and title fields. Invalid plans fail rather than creating unvalidated tasks. Specialist tasks are analysis-only. Ollama does not automatically receive repository contents. CLI workspace selection is process-wide, not isolated per company.

The worker runs only while the server is running. Pausing recurrence does not cancel existing queued or running tasks. A restart marks interrupted running tasks as failed. Failed tasks can be submitted again manually.

## Architecture

```text
Browser dashboard
       |
FastAPI REST API
       |
SQLite (companies, agents, goals, tasks, events)
       |
Single background worker
       |
CTO plan -> validated specialist tasks
       |
Ollama / Codex CLI / Claude CLI
       |
Results and execution events
```

Repository layout:

```text
AI-HQ/
  app.py            API, schema initialization, worker, scheduler
  adapters.py       Experimental CLI execution
  dashboard.html    Browser interface
  start.ps1         Windows startup
  requirements.txt  Python dependencies
  .gitignore        Local data and environment exclusions
  README.md         Project documentation
```

## API

Interactive OpenAPI documentation: http://127.0.0.1:8765/docs

| Method | Path | Purpose |
| --- | --- | --- |
| GET | /api/companies | List companies |
| POST | /api/companies | Create company |
| GET | /api/agents?company_id=1 | List agents |
| PUT | /api/agents/{role}?company_id=1 | Update model and instructions |
| GET | /api/tasks?company_id=1 | List tasks |
| POST | /api/tasks | Queue task |
| GET | /api/goals?company_id=1 | List goals |
| POST | /api/goals | Create goal |
| POST | /api/goals/{gid}/pause | Disable recurrence |
| GET | /api/events?company_id=1 | List execution events |

Task example: `{"title":"Draft a test plan","agent":"QA","company_id":1}`.

Recurring analysis goal: `{"title":"Review launch readiness","company_id":1,"interval_minutes":240}`.

One-time delivery goal: `{"title":"Trim whitespace before saving display names","company_id":1,"deliver_code":true}`.

## Data and security

- Local database: hq.sqlite3 in the project directory. Stop the server before copying it for backup.
- Keep the server bound to 127.0.0.1. No authentication or tenant security boundary is implemented.
- Do not expose this service publicly or run multiple Uvicorn workers.
- Never commit credentials, private prompts, local database files or customer data.
- Hosted CLI providers may receive prompts or accessible project context. Review their privacy and permission settings.
- Codex is configured read-only and Claude tools are disabled; these are not a substitute for OS-level isolation.
- Do not use production credentials or allow automatic merges/deployments.
- Ollama token counts are recorded; CLI usage is not metered by this application. There is no enforced budget cap.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Python not recognized | Install Python and reopen terminal with PATH configured |
| Port 8765 in use | Stop the existing server or choose another port manually |
| Ollama connection refused | Start Ollama and verify port 11434 |
| Model not found | Run ollama list and pull the configured model |
| CLI not found | Install provider CLI and check PATH |
| Batch launcher rejected | Current adapter requires a supported native executable |
| Workspace missing | Set AI_HQ_WORKSPACE to an existing local directory |
| Invalid plan | Configure CTO with a model that reliably emits the required JSON |
| Tasks remain queued | Verify server is running and inspect preceding task results |
| Provider timeout | Check connectivity, authentication and model speed |

## Development and roadmap

Run `python -m unittest discover -s tests -v` before submitting changes. The delivery tests use temporary Git repositories and substitute model and GitHub responses so they can run without provider credentials.

Planned work includes permissions and budget limits, repository settings per company, CI and review status in the dashboard, and general task dependencies.

Contributions should use separate branches and pull requests. Do not include secrets or real customer data in issues or test fixtures.

No license has been selected yet. Public visibility does not itself grant an open-source license.
