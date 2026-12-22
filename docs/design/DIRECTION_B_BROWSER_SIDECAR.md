# DIRECTION B: BROWSER SIDECAR (PHASE 12A)

**Concept:** FormPilot behaves like an intelligent browser companion. The actual form occupies most of the screen while agent activity appears in a compact side panel.  
**Characteristics:** Lightweight, browser-native, minimal overlay, high form fidelity, unobtrusive.  
**Primary Emphasis:** REAL BROWSER + MINIMAL AGENT OVERLAY  

---

## 1. Design Thesis

The Browser Sidecar direction prioritizes the live web application above all else, preserving the native browser browsing experience while docking an intelligent automation companion alongside the active viewport. By restricting the agent interface to a compact, vertically organized side panel (25-30% screen width), users can observe automated interactions exactly as a human would encounter them, with transparent, lightweight feedback on every exploratory probe and discovered dependency.

---

## 2. Primary User Flow

1. **Task Launch:**
   The user navigates to any web form in their standard browser. FormPilot opens as a persistent companion side panel (similar to Chrome DevTools or Edge Copilot).
2. **Form Inspection (Inspect):**
   The side panel displays a compact summary card: `"Form Detected: 12 fields visible, 2 required profile goals missing"`.
3. **Exploratory Probing (Discover):**
   As FormPilot tests candidate inputs, a subtle pin badge appears in the sidecar (`"Probing: Military Veteran"`), while the targeted element in the web page briefly receives a high-contrast focus ring.
4. **State Verification (Verify):**
   The side panel briefly flashes a Delta Card: `"+1 Input Field Revealed (#veteran_id)"`. The rule is confirmed and added to the compact dependency counter.
5. **Autofill & Execution (Execute):**
   The side panel shifts to `"Filling Form: 6/6 fields completed"`. The user watches values stream smoothly into the actual browser form inputs.
6. **Confirmation & Close (Complete):**
   The submission confirmation message appears in the main browser. The sidecar displays a clean completion badge with an option to minimize or review the session log.

---

## 3. Desktop Layout Specification

```
┌───────────────────────────────────────────────────────────────────┬─────────────────────────────┐
│ BROWSER VIEWPORT (75% Width)                                      │ FORMPILOT SIDECAR (25% W)   │
│                                                                   │                             │
│  State Transportation Licensing Portal                            │  FormPilot       ● PROBING  │
│  ───────────────────────────────────────────────────────────────  ├─────────────────────────────┤
│                                                                   │  CURRENT TASK               │
│  Carrier Organization: [ Apex Logistics                ]          │  Register DG Freight Cargo  │
│                                                                   │  Profile: "Apex Logistics"  │
│  Freight Class:        [ Hazardous Materials        ▼ ]           ├─────────────────────────────┤
│  ┌─────────────────────────────────────────────────────────────┐  │  ACTIVE PROBE               │
│  │ * Chemical Hazard Subclass                                  │  │  Testing: Freight Class     │
│  │   [ Class 3 Flammable                          ▼ ]          │  │  Value:   "Hazardous Mat."  │
│  └─────────────────────────────────────────────────────────────┘  │  Delta:   +1 Select Field   │
│  (Targeted Element - Blue Focus Ring)                             ├─────────────────────────────┤
│                                                                   │  CONFIRMED RULES (2)        │
│  Carrier USDOT Number: [ DOT-998821                    ]          │  ✓ hazmat -> reveals:chem   │
│                                                                   │  ✓ chem -> requires:license │
│  [ Submit Carrier Filing ]                                        ├─────────────────────────────┤
│                                                                   │  RECENT EVENTS              │
│                                                                   │  09:42:01 Probe freight     │
│                                                                   │  09:42:02 Delta observed    │
│                                                                   │  09:42:03 Rule confirmed    │
│                                                                   │  09:42:04 Replanning fill   │
│                                                                   ├─────────────────────────────┤
│                                                                   │  [ Pause ]   [ Take Control]│
└───────────────────────────────────────────────────────────────────┴─────────────────────────────┘
```

### Major Regions & Hierarchy:
1. **Primary Browser Area (75% width):**
   * Completely unscaled, native browser viewport with standard scrollbars and page layout.
   * Transient visual annotations injected via content script: 1px focus highlight over current active control; brief emerald glow on newly revealed sections.
2. **Compact Sidecar Panel (25% width, fixed right):**
   * **Header (40px):** FormPilot status badge with pulsing green/blue indicator, compact close/dock buttons.
   * **Task Card (60px):** Single-line task objective and loaded user profile identifier.
   * **Active Probe Card (90px):** Displays the current atomic action in progress (`"Testing: Freight Class"`), its value, and the immediate DOM reaction.
   * **Confirmed Rules Accordion (Flexible height):** Compact vertical list of confirmed dependencies with green checkmarks. Clicking any rule highlights the affected controls in the viewport.
   * **Mini Event Stream (120px):** Scrolling four-line monospace summary of recent engine ticks.
   * **Footer Controls (44px):** Primary Pause / Resume / Takeover buttons anchored to bottom.

---

## 4. Mobile Layout Specification

On mobile screens (< 768px), a 25% side panel is impossible. Direction B adapts using a **Floating Compact HUD + Tap-to-Expand Sheet**:

```
┌────────────────────────────────────────┐
│ [URL Bar] transport.gov/carrier        │
├────────────────────────────────────────┤
│ Carrier Organization                   │
│ [ Apex Logistics                     ] │
│                                        │
│ Freight Class                          │
│ [ Hazardous Materials              ▼ ] │
│                                        │
│ ┌─ FLOATING HUD PILL (Top-Right) ────┐ │
│ │ ● PROBING: Freight Class (3/6)     │ │
│ └────────────────────────────────────┘ │
│                                        │
│ Chemical Hazard Subclass               │
│ [ Class 3 Flammable                ▼ ] │
│                                        │
├────────────────────────────────────────┤
│ ▼ BOTTOM MINI-BAR                      │
│   Discovered: +1 field (chem_class)    │
│   [Tap to inspect agent evidence]      │
└────────────────────────────────────────┘
```

### Mobile Hierarchy Rules:
1. **100% Native Mobile Viewport:** The user views the mobile website in full native responsive layout.
2. **Floating Status Pill:** A compact 32px pill in the upper-right corner indicates the active agent state (`● PROBING`, `● FILLING`).
3. **Bottom Mini-Bar:** A slim 40px bar pinned above the mobile browser chrome displays real-time discovery announcements (`"+1 field revealed"`).
4. **Bottom Sheet Expansion:** Tapping the mini-bar slides up a lightweight modal sheet showing the full confirmed rules list, state delta breakdown, and manual takeover toggle.

---

## 5. Visual Language

* **Typography:** Clean system font hierarchy (`system-ui`, `-apple-system`, `Segoe UI`, `sans-serif`). Monospace font used strictly for field selectors and technical values (`"Freight Class"`, `cargo_class`).
* **Spacing Density:** High vertical compactness. 6px-8px vertical spacing between cards to maximize visible information within the narrow column.
* **Borders & Corners:**
  * 1px solid border (`#d1d5db` in light mode, `#374151` in dark mode) dividing the sidecar from the viewport.
  * 4px corner radii on cards and control buttons.
* **Shadows:** A very subtle 1px divider shadow (`box-shadow: -1px 0 0 rgba(0,0,0,0.05)`) between the sidecar and the browser viewport. Flat cards within the panel.
* **Color Philosophy:**
  * Clean neutral background: matches browser chrome (`#f3f4f6` in light mode, `#111827` in dark mode).
  * Functional accent colors:
    * **Blue (`#3b82f6`):** Active in-flight probe and focus indicator.
    * **Emerald (`#10b981`):** Verified discovery and confirmed dependency rules.
    * **Slate (`#64748b`):** Neutral timestamps and inactive controls.

---

## 6. State-Effect Visualization

In the narrow sidecar layout, the state-effect progression is formatted as a compact vertical stepper card:

```
┌─ DISCOVERY PIPELINE ────────────────────────────────────────┐
│                                                             │
│  [?] HYPOTHESIS                                             │
│      "Freight Class" may reveal Chemical Hazard             │
│      │                                                      │
│      ▼                                                      │
│  [●] SAFE PROBE                                             │
│      Selected: "Hazardous Materials"                        │
│      Observed: +1 field appeared                            │
│      Restored: baseline verified                            │
│      │                                                      │
│      ▼                                                      │
│  [✓] CONFIRMED RULE                                         │
│      Freight Class = HazMat ──> reveals ──> Chemical Hazard │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

---

## 7. Execution Timeline

A high-density, three-column event ticker tailored for narrow horizontal widths:

```
09:42:01  PROBE    freight_class = "HazMat"
09:42:01  DELTA    +1 field visible (#chem_class)
09:42:02  RESTORE  freight_class = "" (restored)
09:42:02  CONFIRM  freight_class -> chem_class
09:42:03  REPLAN   added prerequisite step
09:42:03  FILL     freight_class = "HazMat"
09:42:04  FILL     chem_class = "Class 3"
09:42:05  SUBMIT   Filing submitted successfully
```
