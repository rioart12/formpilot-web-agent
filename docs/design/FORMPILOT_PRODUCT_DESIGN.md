# FormPilot Product Design Specification

## Overview

FormPilot is an autonomous browser agent engineered for dynamic web-form completion. It operates directly against live web forms to identify unmapped inputs, execute active state-effect discoveries via safe probing, and verify downstream DOM mutations before submitting.

This document describes the design philosophy, interface architecture, epistemic state model, component hierarchy, and anti-slop standards established in Phase 17.

## Design Philosophy

FormPilot is designed as an engineering workbench, not a generic SaaS dashboard or AI marketing site. The visual presentation reflects runtime realities:

1. **Utilitarian Clarity**: Every element serves an operational purpose. There are no decorative bento grids, mock analytics charts, or fabricated customer logos.
2. **Deterministic Feedback**: The agent makes its internal model visible. Hypotheses, raw DOM deltas, and verified state effects are displayed with strict epistemic separation.
3. **Primary Viewport Dominance**: The live target form occupies the central visual area. The user observes exactly what the browser agent is inspecting and mutating in real time.
4. **Safety and Human Oversight**: Non-destructive interactions proceed autonomously, but state mutations and final submissions require structured verification and human confirmation.
5. **No AI Slop**: Free of purple/violet gradients, glow effects, floating cards, glassmorphism, marketing hyperbole, and decorative filler.

## Visual Foundations

### Neutral Palette: Slate and Zinc

The interface uses a slate/zinc color system derived from developer-grade technical consoles:

- **Deep Canvas (`--bg-primary`)**: `#090d13` (Dark mode) / `#ffffff` (Light mode)
- **Layer 1 Surface (`--bg-surface`)**: `#0d1117` (Dark mode) / `#f6f8fa` (Light mode)
- **Layer 2 Container (`--bg-card`)**: `#161b22` (Dark mode) / `#ffffff` (Light mode)
- **Subtle Borders (`--border-subtle`)**: `#21262d` (Dark mode) / `#e1e4e8` (Light mode)
- **Default Borders (`--border-default`)**: `#30363d` (Dark mode) / `#d0d7de` (Light mode)
- **Primary Text (`--text-primary`)**: `#f0f6fc` (Dark mode) / `#1f2328` (Light mode)
- **Secondary Text (`--text-secondary`)**: `#8b949e` (Dark mode) / `#656d76` (Light mode)

### The Three-Stage Epistemic Color Model

FormPilot strictly categorizes cognitive states using three distinct hues:

1. **HYPOTHESIS (`--epistemic-hypo-text: #d29922`)**: Amber. Represents speculative or unverified dependencies identified during DOM inspection.
2. **OBSERVED DELTA (`--epistemic-delta-text: #58a6ff`)**: Blue/Cyan. Represents measured changes in DOM state following a safe probe execution.
3. **VERIFIED STATE EFFECT (`--epistemic-confirmed-text: #3fb950`)**: Green. Represents confirmed cause-and-effect rules added to the agent knowledge base.

All three states pass WCAG AA contrast requirements against their respective backgrounds (> 7.4:1).

## Interface Architecture

The single-page technical layout is organized into four main functional zones:

### 1. Minimal Header and Navigation
- Monospace brand badge: `FORMPILOT` with active runtime indicator.
- Live MCP protocol indicator: `MCP: 2025-11-25`.
- AWS Bedrock status indicator.
- Alexa+ simulated experience indicator (truthful status).
- Theme toggle (`Dark` / `Light`).

### 2. Product Landing and Workflow Visualizer
A compact hero section that communicates the complete technical workflow before execution:
- Primary headline and concise explanation of dynamic web-form completion.
- Interactive 5-stage workflow visualizer:
  1. `Hidden Field`: Unmapped input identified behind conditional logic.
  2. `Safe Probe`: Non-destructive trigger applied to candidate controller.
  3. `Field Revealed`: DOM mutation detected and observed in real time.
  4. `Verified Effect`: Dependency registered in agent epistemic model.
  5. `Form Complete`: Form validated and prepared for human confirmation.
- Primary CTA: "Try FormPilot" (smoothly focuses the task input).
- Secondary CTA: "See How It Works" (scrolls to architecture diagram).

### 3. Agent Execution Workbench
The core operating interface divided into two synchronized columns:

#### Left Column (Controls & Context)
- **Task Instruction Input**: Multiline natural-language task prompt.
- **Target URL Input**: URL of the live web form to automate.
- **Convenience Preset Pills**: Fast test scenarios (Grant, Credit, Freight, Wire). These act strictly as input presets and do not constrain execution.
- **Demo Mode Checkbox**: Enables human-visible pacing for live demonstrations.
- **Action Controls**: Primary "Start FormPilot" button with Step, Pause, and Human Takeover controls.
- **Pre-Submission Confirmation Card**: Safety gate requiring explicit human authorization before final submission.
- **Discovered Dependencies ("What FormPilot Learned")**: Visual relationship cards displaying learned field triggers, condition values, and revealed fields.

#### Right Column (Observation & Activity)
- **Live Form Viewport**: Real-time iframe rendering the target form with active element highlight overlays.
- **Epistemic State Evidence Drawer**: Collapsible 3-stage inspection panel showing Hypothesis, Observed Delta, and Confirmed State Effect.
- **Activity Stream**: Timestamped, human-readable log of agent decisions, MCP tool calls, and DOM mutations.

### 4. Architecture and Protocol Verification
A reference section displaying the end-to-end event loop and protocol compliance:
- FormPilot runtime architecture diagram.
- Verified test suite counts (182 / 182 passed).
- MCP specification compliance (2025-11-25 streamable HTTP).

## Accessibility and Ergonomics

- **Contrast Ratios**: Every text combination exceeds WCAG AA standards (minimum 4.5:1 for normal text). Primary text achieves 17.89:1 on dark canvas.
- **Focus Indicators**: High-visibility outline focus rings (`outline: 2px solid var(--accent-primary)`) on all interactive inputs, buttons, and links.
- **Responsive Layout**: Fluid CSS grid reflowing seamlessly across 1440x900 desktop, 1280x800 laptop, and single-column mobile viewports.
- **Keyboard Navigation**: Logical tab order across header, task input, presets, execution controls, and modals.
