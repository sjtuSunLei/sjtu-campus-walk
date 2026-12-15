# Project Structure

All project-owned files stay inside this directory. The following boundaries are intentional.

| Path | Role | Keep in submission |
| --- | --- | --- |
| `src/` | Browser game, map, NPCs, dialogue and SSE client | Yes |
| `backend/` | FastAPI service, DeepSeek agent, tools and knowledge access | Yes; exclude `.venv`, `.env` and `__pycache__` |
| `public/` | Runtime map, sprites, font and NPC daily plans | Yes |
| `knowledge/` | Public official sources, entries and evidence snapshots | Yes; exclude `.local` runtime database when sending source-only copies |
| `scripts/` | Startup, checks, knowledge maintenance and character-sheet conversion | Yes |
| `docs/` | Current design and reference documentation | Yes |
| `art-sources/` | Editable source art and Tiled files | Keep when transferring the full project |
| `dist/` | Generated production build | No; rebuild with `npm run build` |
| `node_modules/` | Installed Node dependencies | No; restore with `npm ci` |
| `output/` | Local runtime logs and generated files | No; ignored by Git |
| `tmp/` | Temporary files | No |

Runtime configuration belongs in `backend/.env`, which is intentionally ignored by Git. Never copy real API keys, cookies or personal profiles into documentation, screenshots or source files.

The active map is `art-sources/tiled/minhang-campus-v2/minhang-campus-v2.tmx`; its runtime export is `public/assets/maps/minhang-campus-v2/`, including the generated `road-mask.json`. NPC relationships, goals and daily plans use the single shared file `public/data/npc-life.json`, read by both the frontend map and backend Agent context. `src/data/dayGoals.ts` defines the first-day checklist and completion rules. `src/data/npcRoutes.ts` maps schedule locations to walkable coordinates, `src/game/pathfinding.ts` computes collision- and road-mask-aware routes, and `src/data/npcLife.ts` estimates route-length-based departure times. Logical NPC positions follow the game clock; rendered sprites use a separate capped visual speed and the supplied three-frame gait.

Production keeps the gate guard out of the LLM path: `src/ui.ts` renders a local registration form for name, identity and college, and visitor guidance links to the official security office. The other six NPCs use `CampusAgent`. Each model conversation requires one LLM-authored persona, then keeps it alongside bounded history, timestamped/scored memories and reflection. `backend/memory.py` performs lightweight keyword, recency and importance retrieval. `backend/official_web.py` registers nine SJTU public sites, discovers same-site pages and returns cleaned text snippets; it never executes page scripts or accepts arbitrary model-generated URLs. `backend/evidence_guard.py` checks claim-to-evidence lexical support, number-unit binding and obvious scope or negation conflicts. Shared source-card formatting lives in `backend/source_cards.py`.

`scripts/build_character_sheet.ps1` converts a 3×4 reference grid into the project's 96×128 nearest-neighbor sprite format.
