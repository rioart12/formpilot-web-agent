# FormPilot: Official Hackathon Final Demo Shot List

**Target Total Duration:** 2 minutes 40 seconds (160 seconds)
**Resolution:** 1920x1080 (1080p, 16:9)
**Frame Rate:** 30 fps
**Anti-Slop Compliance:** Zero em dashes across all text. Purely factual technical specifications.

---

## Detailed Shot Specifications

| Shot # | Time Window | Duration | Framing & Screen Area | Primary Action & State | Key Elements for Evaluators |
|:---:|:---:|:---:|:---|:---|:---|
| **01** | 0:00 - 0:10 | 10s | Form viewport at `/forms/d1_01_grant_scholarship.html` | Display initial state of D1 form with 3 fields visible | Note absence of Grant Code field; establishes core problem |
| **02** | 0:10 - 0:24 | 14s | FormPilot workspace (`http://127.0.0.1:8000/`) | Type target URL and natural language prompt; no preset clicks | Proves pure URL + prompt execution with zero template dependence |
| **03** | 0:24 - 0:36 | 12s | Full workspace: viewport + workbench | Click Start FormPilot; status moves to RUNNING | MCP tool `inspect_form` catalogs initial schema |
| **04** | 0:36 - 0:48 | 12s | Activity stream & goal panel | `map_task_to_fields` identifies missing target input | Agent recognizes unfulfilled goal without guessing |
| **05** | 0:48 - 1:02 | 14s | Workbench discovery section | Status transitions to DISCOVER; safe probe identified | Candidate trigger Academic Track chosen non-destructively |
| **06** | 1:02 - 1:16 | 14s | Live form viewport | Select Postdoctoral Research; Grant Code input appears | Live DOM mutation observed: +1 revealed input in real time |
| **07** | 1:16 - 1:28 | 12s | Triad evidence drawer & learned cards | Confirmed causal effect registered in behavioral graph | Dependency learned empirically from live page behavior |
| **08** | 1:28 - 1:42 | 14s | Form viewport & activity stream | Re-plan dispatches values to all four form fields | Each value verified in DOM immediately after typing |
| **09** | 1:42 - 1:54 | 12s | Activity log & validation badge | `validate_form` runs client-side constraint checks | Confirms 0 errors before initiating submission sequence |
| **10** | 1:54 - 2:06 | 12s | Submission confirmation card | Status transitions to READY TO SUBMIT; review gate | Human-in-the-loop safety card requiring explicit approval |
| **11** | 2:06 - 2:18 | 12s | Viewport and completion modal | User confirms; form submits; green banner displays | Affirmative submission banner observed in live browser DOM |
| **12** | 2:18 - 2:30 | 12s | Alexa+ simulated conversational view | Natural voice request mapped to MCP tool workflow | Truthful presentation of conversational interface adapter |
| **13** | 2:30 - 2:40 | 10s | Architecture and empirical benchmark card | Summary of MCP 2025-11-25, 12 tools, 100% completion | Clear empirical proof: 150 trials, 182 passing test cases |

---

## Technical Visual Standards

1. **Resolution:** Exact 1920x1080 display canvas.
2. **Typography:** Clean sans-serif system typography with high contrast ratios.
3. **Pacing:** Steady real-time execution allowing evaluators to follow DOM state transitions.
4. **Visual Authenticity:** No simulated synthetic animations, no artificial glowing effects. All DOM actions occur in the live browser runtime.
