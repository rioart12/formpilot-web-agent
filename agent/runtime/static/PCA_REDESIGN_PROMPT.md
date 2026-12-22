# PCA — STEP 22/23 PRODUCT REDESIGN PROMPT

You are upgrading an existing **Personal Cognitive Agent (PCA)** Windows desktop application.

The current UI is a very dark 3-column interface with:
- a 52px left navigation rail,
- a command input at the top,
- a large empty execution area when idle,
- a 276px right step-detail panel.

The current execution-map concept is good, but the product still feels like a developer prototype because large regions remain empty and Tasks / Memory / Apps / Files are placeholders.

The attached current screenshot is the baseline. Improve it substantially without destroying the existing dark technical identity.

============================================================
PRODUCT GOAL
============================================================

Make PCA feel like a **real personal computer operator** rather than:
- a chatbot,
- an n8n/Langflow workflow editor,
- a generic AI SaaS dashboard,
- a developer-only monitoring console.

The main visual idea is:

**EXECUTION OBSERVATORY**

The user gives an objective. PCA turns it into an automatically generated execution path, performs real actions, observes the operating system/browser/files, verifies the result, and remembers useful experience.

Core loop:

Observe → Understand → Remember → Reason → Plan → Act → Observe → Verify → Reflect → Learn

Never expose chain-of-thought. Show only concise operational states and evidence.

============================================================
DESIGN REFERENCES
============================================================

Use these references as inspiration, not as copied layouts:

1. Autonomous pipeline / execution view
   https://niebex.com/
   Useful for compact sequential stages, active step treatment, and activity/output density.

2. AI Agent Execution Viewer
   https://dribbble.com/shots/27217106-UX-UI-Design-for-AI-Agent-Platform-Dark-Mode
   Useful for execution summaries, step states, and output/evidence presentation.

3. Dependency/DAG execution view
   https://fermata.run/
   Useful for controlled dependency branches and an inspector.

4. Windows / Fluent 2
   https://fluent2.microsoft.design/components/windows
   Use as the structural language for the Windows-native product.

5. Fluent System Icons
   https://github.com/microsoft/fluentui-system-icons
   Prefer regular monochrome SVG icons for navigation and capability labels.

6. Radix Colors
   https://www.radix-ui.com/colors
   Use only as an accessibility/contrast reference for semantic dark-mode scales.

============================================================
VISUAL DIRECTION
============================================================

Keep the current dark technical atmosphere, but make it more refined and visually balanced.

Base:
- background: #0F1011
- surface: #131416
- raised: #181A1D
- elevated: #1D2024
- border: #24282D
- strong border: #31363D

Text:
- primary: #F1F3F5
- secondary: #A3A9B1
- muted: #6F7781

Semantic:
- planning: #8B6BD9
- browser: #4B8DF8
- filesystem: #D6A21E
- desktop app: #23A8E6
- terminal: #28B77B
- verified/completed: #31C77A
- blocked/recovery: #EF9A2F
- failed/cancelled: #E55353

Rules:
- no purple gradient background
- no cyan/purple neon wash
- no glowing AI orb
- no huge rounded cards
- no excessive glassmorphism
- no fake hologram
- no giant dashboard metrics
- no decorative charts with no meaning
- no generic startup hero
- no fake “thinking…” animation
- no visual chain-of-thought

Use a maximum radius around 8px for major containers and 3–5px for execution blocks.

============================================================
NEW APP SHELL
============================================================

Replace the current thin icon-only rail with a **compact collapsible sidebar**.

Default expanded width: ~210–230px.
Collapsed width: ~56px.

Navigation:

HOME
TASKS
MEMORY
APPS
FILES

Bottom:
SETTINGS
SYSTEM STATUS

Keep the navigation restrained and desktop-native.

Each item has:
- Fluent-style icon
- label
- optional small unread/activity marker

Do not make navigation look like a social media app.

============================================================
HOME — COMMAND-FIRST WORKSPACE
============================================================

The Home screen should not look empty when idle.

Top header:

Personal Cognitive Agent                    Ready   ● Online   ● Voice

Below header, use a command composer that feels like a Windows productivity tool.

Label:
COMMAND

Input placeholder:
“Tell PCA what you want to accomplish…”

Composer supports:
- multiline text
- microphone button
- Run
- keyboard shortcut hint

Remove visually repetitive pill presets from the first screen.
Instead provide a small “Examples” trigger that opens a compact command menu.

============================================================
IDLE HOME STATE
============================================================

When no task is running, the large center area must NOT be empty.

Show a compact overview:

LEFT / CENTER:

WELCOME BACK

“Ready to operate your computer.”

Then a set of meaningful quick actions:

Research
Desktop
Files
Terminal
Voice

These are compact action launchers, not large cards.

CENTER/LOWER:
RECENT ACTIVITY

Display the last 5 real tasks with:
- task title
- time
- duration
- final state
- number of verified actions

RIGHT:
SYSTEM CONTEXT

Show:
- Browser: Chrome / Edge detected
- Profiles available
- Authorized roots
- Microphone
- Voice engine
- Local LLM / Remote LLM state

Only show real data.

============================================================
ACTIVE TASK — EXECUTION OBSERVATORY
============================================================

When a task begins, replace the idle overview with a focused execution view.

Header:

CURRENT TASK
“Buka Chrome, cari paper, download, rename, lalu pindahkan.”

Status:
RUNNING · 4/8 steps · 3.8s

Main area:

Use an automatically generated execution path.

Do NOT use a free-form workflow editor.
Do NOT require drag-and-drop.
Do NOT require manual node placement.

The execution path should look more like a **rail / activity graph / orchestration map**.

Example:

UNDERSTAND
   ↓
PLAN
   ↓
OPEN CHROME
   ↓
USE UPI PROFILE
   ↓
SEARCH PAPER
   ↓
DOWNLOAD
   ↓
RENAME
   ↓
MOVE
   ↓
VERIFY

Nodes should remain compact.

============================================================
NODE DESIGN
============================================================

Each node contains:

[icon] capability
ACTION TITLE
one-line description
status / duration

Example:

┌────────────────────────────────────┐
│ ◉ BROWSER                          │
│ Search Google                      │
│ Graph RAG paper                    │
│                                    │
│ ✓ Verified                    2.4s │
└────────────────────────────────────┘

Node states:

WAITING
PLANNED
RUNNING
OBSERVING
VERIFYING
COMPLETED
FAILED
BLOCKED
RECOVERING
RETRYING
CANCELLED

The active node gets a subtle border and activity marker.

Connector behavior:
- gray = future
- semantic capability color = current path
- green = verified completed path
- red/orange = failure or recovery path

Connector animation must be extremely subtle.

============================================================
LARGE TASKS
============================================================

Fix the current 50+ subtask limitation.

Use a controlled viewport with:
- vertical execution rail
- automatic layout
- branch grouping
- collapse/expand of completed groups
- “focus current step” button
- zoom 80–120%
- optional fit-to-task

Do NOT introduce an infinite canvas by default.

For very large tasks, group nodes:

PHASE 1 — Research
   8 verified actions

PHASE 2 — Filesystem
   5 verified actions

PHASE 3 — Verification
   3 verified actions

Clicking a phase expands it.

============================================================
RIGHT PANEL — LIVE CONTEXT
============================================================

The right panel should no longer feel empty and static.

When no node is selected:

LIVE CONTEXT

System state
Browser
Filesystem
Desktop
Voice

When a node is selected:

STEP DETAIL

Action:
Open Chrome

Capability:
DesktopAppCapability

Target:
Chrome

Profile:
UPI

Status:
RUNNING

OBSERVATION
Waiting for Chrome window...

VERIFICATION
Pending

For completed actions:

VERIFICATION
✓ Process detected
✓ Window detected
✓ Requested profile loaded

Evidence must be real.

============================================================
IN-FLIGHT INTERVENTION
============================================================

Add safe intervention without turning the workflow into a manual editor.

When a step has not executed yet, provide:

Edit input
Skip step
Pause task

Only expose actions appropriate for the current task and risk level.

For risky/destructive/external actions:

USER CONFIRMATION REQUIRED

[Cancel] [Confirm]

Never allow hidden destructive actions.

============================================================
TASKS PAGE
============================================================

Implement the Tasks page as a genuine task history interface.

Sections:

ACTIVE
RECENT
FAILED / BLOCKED

Each row shows:
- task title
- status
- duration
- verified steps / total
- timestamp

Click a task to open its historical execution map.

Do not show fake analytics dashboards.

============================================================
MEMORY PAGE
============================================================

Implement the Memory page.

The visual concept is **structured agent memory**, not chat history.

Tabs:

USER MODEL
EXPERIENCES
PREFERENCES

USER MODEL example:

Browser
Chrome profile: UPI
Status: CONFIRMED

File organization
Research papers → Documents/Research
Status: OBSERVED

Never promote an inferred preference automatically to CONFIRMED.

Use statuses:
OBSERVED
INFERRED
CANDIDATE
CONFIRMED
SUPERSEDED

EXPERIENCES example:

Research download workflow

Pattern learned:
Download → Rename → Move → Verify

Source:
3 successful interactions

Important:
User Model and Experience are different concepts.

============================================================
APPS PAGE
============================================================

Create a searchable application inventory.

Sections:

DETECTED APPS
RECENTLY USED
SUPPORTED CAPABILITIES

Each app shows:
- icon
- name
- executable
- capability support
- last used

Examples:
Chrome
Edge
Notepad
Calculator
File Explorer
Terminal

Use actual detected applications.

============================================================
FILES PAGE
============================================================

Create a lightweight file workspace based only on authorized roots.

Show:

Desktop
Documents
Downloads
Pictures
OneDrive

Do not expose protected directories.

Use breadcrumb navigation.

Allow:
- inspect
- open
- search
- rename
- move
- create folder

Respect all existing filesystem safety rules.

============================================================
VOICE UX
============================================================

The Mic interaction should be upgraded visually.

States:

IDLE
Listening
Transcribing
Ready
Error

During recording:

MIC ACTIVE
Listening for your command...

Use a simple waveform/activity indicator.

No fake sound visualizer.

The waveform must reflect actual audio state if available; otherwise show a static activity marker.

Voice and text commands must use the same PCA pipeline.

============================================================
COMPUTER VISION / DESKTOP CONTROL PREPARATION
============================================================

Design the UI so future computer-use vision can be added cleanly.

Add an optional “Computer View” area inside the task detail view.

When a future vision capability is available, it can show:

Current desktop
Detected application
Target UI element
Action
Observation

For now, do not pretend vision exists.

Show:

Computer Vision
Not enabled

Do not fake screenshot analysis.

============================================================
BROWSER AUTHENTICATION / HUMAN HANDOFF
============================================================

Design browser tasks so a human handoff state can be shown clearly.

Example:

LOGIN REQUIRED

Chrome opened.
Please complete sign-in manually.
PCA will resume after the target page becomes available.

Buttons:

Resume detection
Cancel task

Never expose:
- passwords
- cookies
- session tokens
- secret credentials

============================================================
SELF-HEALING VISUALIZATION
============================================================

When something fails:

MOVE FILE
× Destination missing

↓

RECOVERY
Creating required directory

↓

RETRY
Moving file

↓

VERIFY
✓ Destination file exists

This is one of the strongest PCA differentiators.
Make it visible but concise.

============================================================
REFLECTION / LEARNING
============================================================

At the end of a successful task:

REFLECT
✓ Experience recorded

Do not display raw internal reasoning.

Clicking it opens a compact explanation:

Experience recorded

What happened:
Research paper workflow succeeded.

Reusable lesson:
Missing destination folders can be created before moving artifacts.

Do not automatically claim a user preference from this experience.

============================================================
SYSTEM STATUS
============================================================

Use a compact status strip instead of giant metrics.

Backend ● Online
WebSocket ● Connected
Voice ● Ready
Browser ● Available
Filesystem ● Restricted
LLM ● Optional

Each state must use real runtime diagnostics.

============================================================
RESPONSIVE WINDOWS DESKTOP BEHAVIOR
============================================================

Optimize for:
1366×768
1440×900
1920×1080

At 1366×768:
- sidebar can collapse to 56px
- main execution area remains dominant
- right inspector remains at least 300px when task is active

At larger windows:
- increase execution map breathing room
- do not scale text excessively

============================================================
ACCESSIBILITY / POLISH
============================================================

Use:
- visible focus states
- keyboard navigation
- proper aria labels
- minimum readable text size
- contrast-aware semantic colors

Do not overuse uppercase labels. Use uppercase only for small technical section labels.

============================================================
ARCHITECTURAL RULES
============================================================

DO NOT rewrite:
- PersonalBrain
- SessionOrchestrator
- FastAPI
- WebSocket backend
- Browser Capability
- Desktop Capability
- Filesystem Capability
- Terminal Capability
- VoiceService
- Agent Harness
- safety/permission system

Reuse the existing event system.

Execution Map state must come from real BrainEvent/WebSocket state.

Do not create a second fake state machine for visual animation.

============================================================
REAL-WORLD VERIFICATION RULE
============================================================

Never visually mark a step successful solely because the action function returned.

Completion should be displayed as VERIFIED when external evidence confirms the intended effect.

Examples:

Browser:
✓ target page loaded

Desktop:
✓ process/window detected

Filesystem:
✓ destination exists

Terminal:
✓ exit code 0 and expected output

Voice:
✓ audio captured and transcript produced

============================================================
PERFORMANCE
============================================================

Target approximately 8GB RAM and CPU-only systems.

Avoid:
- WebGL
- 3D
- particle systems
- animated backgrounds
- expensive SVG effects
- continuous re-rendering of entire task graphs

Use:
- DOM
- lightweight SVG connectors
- CSS transitions
- incremental event updates

============================================================
IMPLEMENTATION PHASES
============================================================

Do NOT attempt everything in one uncontrolled rewrite.

PHASE 1 — Shell and Home
- new sidebar
- improved command composer
- non-empty idle dashboard
- system status

PHASE 2 — Execution Observatory
- real event integration
- improved execution map
- large task grouping
- right context inspector
- recovery/retry visualization

PHASE 3 — Tasks
- real task history
- historical execution map

PHASE 4 — Memory
- User Model
- Experience Engine
- preference/status presentation

PHASE 5 — Apps + Files
- real detected apps
- authorized-root file workspace

PHASE 6 — Voice UX
- real voice state visualization

PHASE 7 — Future Computer Vision UI
- capability placeholder only

============================================================
TESTING REQUIREMENTS
============================================================

Before modifying code, inspect:
- current frontend files
- backend event payloads
- current WebSocket client
- task reducer/state
- navigation implementation
- voice state handling

Then implement incrementally.

Add/maintain tests for:
- navigation
- task history
- memory rendering
- execution event reducer
- duplicate/out-of-order events
- real-time active step
- verification state
- recovery state
- blocked confirmation
- cancellation
- voice states

Then run the existing regression suite.

Do not remove tests to make the suite pass.

============================================================
ANTI-SLOP CHECKLIST
============================================================

Reject any design that contains:

- giant hero
- generic AI sparkle graphics
- glowing orb
- fake chat conversation as primary UI
- workflow editor drag/drop as primary interaction
- neon cyberpunk styling
- purple/cyan gradient overload
- excessive glass cards
- 15+ decorative metric cards
- meaningless charts
- fake AI reasoning
- fake success

The product should communicate:

“I tell PCA what I need.
PCA understands it.
PCA plans it.
PCA operates my computer.
I can see what it is doing.
I can see proof that it succeeded.
PCA remembers useful experience.”

============================================================
FINAL ACCEPTANCE CRITERIA
============================================================

The redesign is complete only when:

[ ] Home no longer feels empty when idle.
[ ] Navigation is fully usable.
[ ] Tasks page works with real history.
[ ] Memory page works with real UserModel/ExperienceEngine data.
[ ] Apps page reads real detected apps.
[ ] Files page reads only authorized roots.
[ ] Execution Map still reflects real BrainEvents.
[ ] Large task execution remains readable.
[ ] Current step is obvious.
[ ] Verification evidence is obvious.
[ ] Recovery/retry is visually understandable.
[ ] Confirmation/blocking is clear.
[ ] Voice states are real.
[ ] Future computer-vision capability is represented without pretending it exists.
[ ] Browser human-handoff state is supported.
[ ] Existing capabilities keep working.
[ ] Existing safety rules remain intact.
[ ] No fake execution states exist.
[ ] Existing regression tests still pass.
[ ] Packaged Windows EXE is rebuilt and smoke-tested.

At the end, provide:
1. exact files changed
2. UX changes
3. backend/event changes, if any
4. screenshots or test evidence
5. regression results
6. packaged EXE validation
7. remaining limitations
