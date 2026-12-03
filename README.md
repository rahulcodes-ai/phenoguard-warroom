# PhenoGuard WarRoom

**Live 3D AI Agent Cyber-Defense Visualizer** powered by **FastAPI**, **WebSockets**, **Three.js**, and [`PhenoGuard`](https://github.com/rahulcodes-ai/phenoguard).

Watch a simulated rogue AI agent fire destructive commands (`rm -rf`, `DROP TABLE`, `.env` reads), trigger secret leaks, and hit retry/spend limits while `PhenoGuard` intercepts every call pre-execution in real time.

## Features
- **Live 3D WebGL Command Center:** Glowing neon cores, attack trajectories, impact particle sparks, shockwaves, and synthesized Web Audio SFX.
- **Real-Time WebSocket Stream:** Every interception event streams live from FastAPI to the browser HUD.
- **Powered by Live `PhenoGuard` Engine:** Zero real OS execution — all agent tools are sandboxed dummy functions wrapped with `@guard.protect`.

## Quick Start

```bash
git clone [https://github.com/rahulcodes-ai/phenoguard-warroom.git](https://github.com/rahulcodes-ai/phenoguard-warroom.git)
cd phenoguard-warroom
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --reload