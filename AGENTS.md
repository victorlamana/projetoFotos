# Agent Rules

## Prompt Cache & Session Handoff

### 180-Second Heartbeat for Long-Running Work
- Always set a heartbeat for 180 seconds when running any long command, test, subagent, swarm, or build to avoid a cold cache.
- Run long-running scripts, builds, tests, subagents, or swarm tasks in the background with a 3-minute (180s) timer/notification timeout so the session automatically checks in and keeps the prompt cache warm instead of letting it expire while idle.

### Session Wrap-Up & Context Handoff
- Before ending a long session or taking a break while the cache is still warm, compact the conversation context (e.g., run `/compact`) so resuming later avoids cold-sending the entire context history.
- Alternatively, whenever completing a task or development phase—or pausing work until a later session—update a project handoff document (reusing any existing handoff doc, or creating `HANDOFF.md`) with current status, key decisions, changed files, and next steps, and provide a concise, ready-to-paste continuation prompt for starting a new session cleanly without cold-loading the prior history.
