# FORMPILOT DESIGN LANGUAGE: SYNTHESIS & SPECIFICATION (PHASE 12A)

**Product:** FormPilot  
**Design Philosophy:** "An intelligent engineering tool that happens to understand forms"  
**Status:** Recommended Production Specification  

---

## 1. Core Philosophy & Design Character

FormPilot avoids the aesthetic clichés of commercial generative AI (purple/cyan gradients, floating glass cards, fake terminal scans, decorative neural meshes, and conversational chat bubbles). Instead, it embodies the calm, precise, utilitarian character of high-craft developer tools and observability platforms (Chrome DevTools, Linear, Grafana, Raycast).

Every visual element must answer a functional requirement:
* If an element changes color, it signals an empirical state change.
* If a border appears, it delineates a physical DOM boundary or verified causal rule.
* If a timestamp is displayed, it anchors an auditable browser event.

---

## 2. Layout Principles & Workspace Geometry

### 2.1 Desktop Layout: Co-Presence Split Pane
* **Default Ratio:** 60% Live Browser Viewport / 40% Discovery Workbench.
* **Separation:** 1px solid vertical divider (`#e2e8f0` / `#27272a`) with a draggable handle allowing the user to adjust the split between 50/50 and 80/20.
* **Vertical Structure:**
  * Top Bar: Unified 44px navigation and execution control bar.
  * Left Column: Unscaled native browser viewport with interactive annotation layer.
  * Right Column: Three vertically stacked cards:
    1. Behavioral Graph (Discovered Causal Rules): 35% height.
    2. Active State Delta & Probe Inspector: 25% height.
    3. Chronological Event Stream: 40% height.

### 2.2 Mobile Layout: Viewport First with Persistent Peek Drawer
* Live browser viewport occupies 100% of the mobile screen width.
* A 44px sticky "Discovery Peek Bar" sits above the mobile browser chrome, displaying the latest confirmed rule.
* Swiping up expands the bottom drawer to 65% screen height, revealing the Behavioral Graph and Event Log in clean tabbed views.

---

## 3. Typography System

The typography enforces a strict distinction between prose instructions and technical DOM identifiers:

| Role | Font Family | Size | Weight | Line Height | Tracking | Purpose |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **App Title & Brand** | Monospace Stack | 13px | Semibold (600) | 16px | +0.02em | FormPilot wordmark |
| **Section Headings** | Sans-Serif Stack | 11px | Bold (700) | 14px | +0.05em | Uppercase card labels |
| **Primary UI Body** | Sans-Serif Stack | 13px | Regular (400) | 18px | Normal | Descriptions & task text |
| **Field Identifiers** | Monospace Stack | 12px | Medium (500) | 16px | -0.01em | DOM IDs, attributes, values |
| **Telemetry & Log** | Monospace Stack | 11px | Regular (400) | 16px | Normal | Timestamps, status verbs |
| **Status Badges** | Sans-Serif Stack | 10px | Bold (700) | 12px | +0.04em | Tri-state badges |

* **Sans-Serif Stack:** `-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif`
* **Monospace Stack:** `"JetBrains Mono", "SF Mono", Menlo, Consolas, "Liberation Mono", monospace`

---

## 4. Color Architecture & Semantic Roles

FormPilot uses a restrained 90% neutral slate/zinc base, reserving color exclusively for operational state feedback:

### 4.1 Neutral Base Palette
* **Light Mode:**
  * Background Ground: `#ffffff`
  * Card Surface: `#f8fafc` (Slate-50)
  * Elevated Card Surface: `#f1f5f9` (Slate-100)
  * Subtle Borders: `#e2e8f0` (Slate-200)
  * Strong Borders: `#cbd5e1` (Slate-300)
  * Primary Text: `#0f172a` (Slate-900)
  * Muted Text: `#64748b` (Slate-500)
* **Dark Mode:**
  * Background Ground: `#09090b` (Zinc-950)
  * Card Surface: `#18181b` (Zinc-900)
  * Elevated Card Surface: `#27272a` (Zinc-800)
  * Subtle Borders: `#27272a` (Zinc-800)
  * Strong Borders: `#3f3f46` (Zinc-700)
  * Primary Text: `#f4f4f5` (Zinc-100)
  * Muted Text: `#a1a1aa` (Zinc-400)

### 4.2 Semantic State Colors
Color is never decorative; it directly communicates epistemic state:

| Semantic State | Tone Name | Border / Accent | Background Tint | Meaning & Application |
| :--- | :--- | :--- | :--- | :--- |
| **HYPOTHESIS** | Amber | `#f59e0b` | `rgba(245, 158, 11, 0.08)` | Unverified semantic prior from LLM. Dashed border. |
| **PROBE** | Slate-Blue | `#3b82f6` | `rgba(59, 130, 246, 0.08)` | In-flight safe atomic probe or active DOM focus. |
| **OBSERVED** | Cyan | `#06b6d4` | `rgba(6, 182, 212, 0.08)` | Measured DOM delta (newly visible or enabled node). |
| **CONFIRMED** | Emerald | `#10b981` | `rgba(16, 185, 129, 0.08)` | Formally verified causal rule in Behavioral Graph. |
| **BLOCKED / ERROR**| Rose | `#ef4444` | `rgba(239, 68, 68, 0.08)` | Validation error, blocked action, or budget exhausted. |
| **NEUTRAL** | Slate | `#64748b` | `rgba(100, 116, 139, 0.06)` | Idle state, baseline controls, inactive rules. |

---

## 5. Trust UX: Visual Epistemic Separation

The interface strictly prohibits collapsing unverified predictions with verified empirical observations:

```
┌─ [HYPOTHESIS] ──────────────────────────────────────────────┐
│ Dashed border (Amber). Italicized label.                    │
│ "Prior guess: selecting Veteran may reveal license field."  │
└─────────────────────────────────────────────────────────────┘
                             ↓
┌─ [OBSERVED DELTA] ──────────────────────────────────────────┐
│ Solid border (Cyan/Blue). Key-value mutation list.          │
│ "DOM Delta: +1 input element (#license_no) visible."        │
└─────────────────────────────────────────────────────────────┘
                             ↓
┌─ [CONFIRMED EFFECT] ────────────────────────────────────────┐
│ Solid border (Emerald). Monospace arrow token.              │
│ "Rule Verified: Veteran ──[REVEALS]──> license_no"          │
└─────────────────────────────────────────────────────────────┘
```

Rules:
1. An LLM guess can never display an emerald checkmark.
2. An unprobed hypothesis cannot appear in the Behavioral Graph.
3. Every confirmed rule in the graph must have an expandable audit link connecting back to its physical DOM delta record and timestamp.

---

## 6. Surfaces, Elevation & Borders

* **Elevation:** Strict flat planar model. No multi-level floating cards.
* **Borders:** Crisp 1px solid borders (`border-slate-200` / `border-zinc-800`).
* **Corner Radius:**
  * Containers & Cards: 4px.
  * Inputs & Buttons: 4px.
  * Inline Badges: 2px.
  * Zero pill shapes (9999px radius is forbidden).
* **Shadows:** Default is zero box shadow. Drop shadows are used exclusively for detached floating menus and tooltips (`box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1)`).

---

## 7. Motion & Animation Rules

Animations must be functional, rapid, and non-distracting:
* **Duration:** 100ms to 200ms maximum. Never exceed 250ms.
* **Easing:** `cubic-bezier(0.16, 1, 0.3, 1)` (ease-out quint) for snappy deceleration.
* **Permitted Animations:**
  1. **DOM Flash Highlight:** When an action reveals new fields, the newly visible controls pulse once with a 1px emerald border for 600ms, then settle into standard styling.
  2. **Rule Snapping:** When an empirical effect is confirmed, the new rule badge slides into the Behavioral Graph with a 120ms vertical slide-in and fade.
  3. **Drawer Expansion:** Mobile drawer open/close transitions at 180ms.
* **Forbidden Animations:**
  * Zero spinning loading graphics with rainbow colors.
  * Zero glowing ambient pulses.
  * Zero continuous background grid animations.

---

## 8. Keyboard Ergonomics & Accessibility

Every operation in FormPilot is keyboard accessible:
* `Space`: Step / Execute next atomic probe or fill step.
* `⌘P` / `Ctrl+P`: Pause / Resume autonomous execution.
* `⌘T` / `Ctrl+T`: Take Control (manual human override).
* `Esc`: Close detail drawer or cancel active modal.
* `↑` / `↓`: Navigate execution events in the timeline.
* `Enter`: Expand selected event to inspect full pre/post state delta.
