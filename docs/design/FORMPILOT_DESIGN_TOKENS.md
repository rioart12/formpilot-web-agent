# FormPilot Design Tokens & Style System

## Overview

This specification catalogs the CSS design tokens used across the FormPilot workbench. All tokens are defined in `frontend/tokens.css` and support both dark and light modes.

Tokens are engineered to provide maximum legibility, utilitarian developer-tool aesthetic, and strict WCAG AA accessibility compliance.

## Color Tokens

### Dark Mode Palette (Default)

| Token Name | Value | Purpose | WCAG Contrast |
| :--- | :--- | :--- | :--- |
| `--bg-primary` | `#090d13` | Deep page background | Base |
| `--bg-surface` | `#0d1117` | Card surface and panel background | Base |
| `--bg-card` | `#161b22` | Raised containers, inputs, viewport | Base |
| `--bg-card-hover` | `#1f242c` | Interactive hover states | N/A |
| `--border-subtle` | `#21262d` | Inner container dividing borders | 1.4:1 (non-text) |
| `--border-default` | `#30363d` | Input boundaries, card borders | 2.1:1 (UI component) |
| `--border-focus` | `#58a6ff` | Active focus rings | 7.49:1 |
| `--text-primary` | `#f0f6fc` | High-contrast headings and primary labels | 17.89:1 (Pass AAA) |
| `--text-secondary` | `#8b949e` | Metadata, timestamps, helper labels | 5.22:1 (Pass AA) |
| `--text-muted` | `#6e7681` | Inactive placeholders, subtle hints | 3.65:1 (decorative/hint) |
| `--accent-primary` | `#58a6ff` | Interactive buttons, active links | 7.49:1 |
| `--accent-hover` | `#79c0ff` | Button hover state | 9.94:1 |

### Light Mode Palette

| Token Name | Value | Purpose | WCAG Contrast |
| :--- | :--- | :--- | :--- |
| `--bg-primary` | `#ffffff` | Clean white page background | Base |
| `--bg-surface` | `#f6f8fa` | Subtle light gray card surfaces | Base |
| `--bg-card` | `#ffffff` | Elevated input fields and cards | Base |
| `--bg-card-hover` | `#f3f4f6` | Interactive hover states | N/A |
| `--border-subtle` | `#e1e4e8` | Dividers and interior boundaries | Base |
| `--border-default` | `#d0d7de` | Primary borders and card outlines | Base |
| `--border-focus` | `#0969da` | Keyboard focus ring | Base |
| `--text-primary` | `#1f2328` | High-contrast body and heading text | 15.80:1 (Pass AAA) |
| `--text-secondary` | `#656d76` | Secondary labels and descriptions | 5.34:1 (Pass AA) |
| `--text-muted` | `#8c959f` | Inactive placeholders | 3.20:1 |
| `--accent-primary` | `#0969da` | Primary action buttons | 4.88:1 (Pass AA) |
| `--accent-hover` | `#0854b0` | Action button hover state | 6.52:1 (Pass AA) |

## Epistemic State Tokens

FormPilot uses a three-stage epistemic categorization model. Each state has dedicated foreground, background, and border tokens:

### 1. HYPOTHESIS
Speculative dependency detected during static DOM inspection.

- Dark Mode Text: `#d29922` (Amber, Contrast: 7.50:1)
- Dark Mode Background: `rgba(210, 153, 34, 0.12)`
- Dark Mode Border: `#9e6a03`
- Light Mode Text: `#9a6700`
- Light Mode Background: `rgba(154, 103, 0, 0.10)`
- Light Mode Border: `#d4a72c`

### 2. OBSERVED DELTA
Raw DOM state mutation detected after a safe probe.

- Dark Mode Text: `#58a6ff` (Blue, Contrast: 7.49:1)
- Dark Mode Background: `rgba(88, 166, 255, 0.12)`
- Dark Mode Border: `#1f6feb`
- Light Mode Text: `#0969da`
- Light Mode Background: `rgba(9, 105, 218, 0.10)`
- Light Mode Border: `#54aeff`

### 3. VERIFIED STATE EFFECT
Confirmed causal rule incorporated into agent epistemic model.

- Dark Mode Text: `#3fb950` (Green, Contrast: 7.45:1)
- Dark Mode Background: `rgba(63, 185, 80, 0.12)`
- Dark Mode Border: `#238636`
- Light Mode Text: `#1a7f37`
- Light Mode Background: `rgba(26, 127, 55, 0.10)`
- Light Mode Border: `#4ac26b`

## Typography Tokens

```css
--font-sans: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans", Helvetica, Arial, sans-serif;
--font-mono: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, "Liberation Mono", monospace;

--font-size-xs: 11px;
--font-size-sm: 12px;
--font-size-base: 13px;
--font-size-md: 14px;
--font-size-lg: 16px;
--font-size-xl: 18px;
--font-size-2xl: 22px;
--font-size-3xl: 28px;
```

## Spacing and Radius Scale

```css
--space-1: 4px;
--space-2: 8px;
--space-3: 12px;
--space-4: 16px;
--space-5: 20px;
--space-6: 24px;
--space-8: 32px;

--radius-sm: 4px;
--radius-md: 6px;
--radius-lg: 8px;
--radius-xl: 12px;
--radius-full: 9999px;
```

## Anti-Slop Enforcement

1. **No Em Dashes**: The em dash character is strictly excluded from all user-facing strings and documentation. Colons, hyphens, and commas are used instead.
2. **No Purple AI Gradients**: Backgrounds are strictly solid slate/zinc with subtle 1px borders.
3. **No Decorative Bento Grids**: Every card houses functional runtime state (Live Viewport, Discovered Dependencies, Epistemic Drawer, Activity Stream).
4. **Deterministic Pacing**: No arbitrary animated progress bars. Progress reflects actual stage transitions emitted by the backend agent.
