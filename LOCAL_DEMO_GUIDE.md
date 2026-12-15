# Local Setup and Demo Guide

This guide explains how to run the project locally with DeepSeek and the configured campus data tools.

## Requirements

- Node.js 20.19+ or 22.12+
- Python 3.11+
- Windows PowerShell for the bundled launch scripts

Commands below use the Windows virtual-environment path. On macOS or Linux, replace `backend/.venv/Scripts/python.exe` with `backend/.venv/bin/python`.

## Install

From the project root:

```powershell
npm ci
python -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
Copy-Item backend/.env.example backend/.env
```

Edit `backend/.env` and provide the required values. Keep real credentials out of source files and browser variables.

## Prepare the knowledge database

The knowledge package in `knowledge/` contains public source records, entries and evidence snapshots. Build the local read-only SQLite database with:

```powershell
backend/.venv/Scripts/python.exe -X utf8 -m backend.knowledge import
```

The generated database is stored under `knowledge/.local/` and is ignored by Git. A custom database path can be selected with `KNOWLEDGE_DB`.

## Start

Check the local environment without starting services:

```powershell
.\scripts\start_demo.ps1 -CheckOnly
```

Start the frontend and backend and open the default browser:

```powershell
.\scripts\start_demo.ps1 -OpenBrowser
```

If PowerShell script execution is restricted, use the same launcher directly:

```powershell
backend/.venv/Scripts/python.exe -X utf8 scripts/demo_launcher.py --open-browser
```

Default addresses:

- Frontend: `http://127.0.0.1:4173/`
- Backend health check: `http://127.0.0.1:8000/api/health`

Stop the current run from its launch terminal with Enter or Ctrl+C.

## What to try

- Move with WASD or the arrow keys, press `E` to interact and `M` to open the campus map.
- Visit 陈师傅 at 思源门 to complete the local registration form. This flow does not call the model.
- Ask 小田 about a course or teacher review, or search 水源社区 for campus discussion.
- Ask 小布 about an official campus policy. The backend checks the local knowledge base first and may query registered SJTU websites when the local data has no reliable match.
- Open the sources panel after an answer to inspect the publisher, scope, validity and limitations.
- Press Esc to open the handbook, review first-day goals, change the local registration or return to the title screen.

Example questions:

```text
帮我看看张跃辉老师在选课社区上的风评
查《高等数学》的评价
水源搜一下 校园卡丢了怎么办
校园卡丢了怎么挂失、补办和充值？
图书馆可以借多久？
宿舍空调怎么租赁？
```

## Troubleshooting

- Missing dependencies or runtime assets: run `.\scripts\start_demo.ps1 -CheckOnly` and follow the reported path.
- Port already in use: stop the process that owns port 4173 or 8000 from its own terminal.
- Frontend reachable but chat disconnected: confirm the backend is running at `http://127.0.0.1:8000/api/health`.
- Model or external-service failure: check `backend/.env`, network access and service quotas. Do not place credentials in frontend code.
- Logs are written under the ignored `output/local-demo/` directory.
