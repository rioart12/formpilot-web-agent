# FormPilot: Hackathon Demo Shot List

**Target Total Duration:** 2 minutes 45 seconds  
**Format:** Multi-shot storyboard for video recording and judging review  
**Anti-Slop Rule:** Zero em dash characters across all text  

---

## Shot List Table

| Shot # | Timestamp | Screen / Framing | User / Agent Action | What Judges Should Notice | Why This Shot Matters |
|:---:|:---:|:---|:---|:---|:---|
| **01** | 0:00 - 0:12 | Browser window showing D1 form (`/forms/d1_01_grant_scholarship.html`) | Hover over initial fields (Full Name, Institution, Academic Track). | There is no Grant Code field visible in the initial DOM. | Establishes the real-world problem: forms hide required inputs behind dynamic triggers. |
| **02** | 0:12 - 0:25 | Code terminal or alert modal | Attempt naive single-pass fill of `grant_code: "LAB-992"`. | Script errors because the DOM selector `#grant_code` is missing or hidden. | Proves why standard LLMs and static scrapers fail on dynamic web applications. |
| **03** | 0:25 - 0:38 | FormPilot Product Mode UI (`http://127.0.0.1:8000/`) | Full window view showing the split-pane workspace. | Left pane displays the live form; right pane displays the discovery workbench. | Demonstrates a clean, utilitarian interface without decorative AI marketing slop. |
| **04** | 0:38 - 0:50 | Top task input panel | Cursor selects "Grant Application" preset or types natural instruction. | Input URL and natural task are populated into clean text inputs. | Highlights that natural language + live URL is the primary, intuitive product entry point. |
| **05** | 0:50 - 1:05 | Split workspace (Live Viewport + Activity Stream) | User clicks "Start FormPilot". Status changes to `RUNNING`. | Activity stream logs `INSPECT` and `TASK`. Unfulfilled goal identified: `grant_code`. | Shows the agent actively reasoning about what is missing before touching the form. |
| **06** | 1:05 - 1:20 | Close-up on Live Form Viewport | Agent selects "Postdoctoral Research" on `#academic_track`. | The hidden container `#grant_code_container` instantly becomes visible in the iframe. | Shows real physical DOM mutation caused by active exploratory probing. |
| **07** | 1:20 - 1:35 | Workbench card: `WHAT FORMPILOT LEARNED` | Workbench updates with new causal dependency badge. | Badge shows: `academic_track = "Postdoctoral Research" -> REVEALS -> grant_code`. | Proves the agent did not hardcode the rule; it discovered it from live DOM feedback. |
| **08** | 1:35 - 1:50 | Live Viewport field filling | Agent replans and inputs values into all four target fields. | Each field fill is followed by an affirmative DOM checkmark and value confirmation. | Validates that values are physically present in the live DOM, not just in agent memory. |
| **09** | 1:50 - 2:05 | Top of Workbench: `READY TO SUBMIT` card | Confirmation card reveals summary. User clicks "Confirm & Submit". | The agent deliberately pauses before submitting, requiring human verification. | Highlights human-in-the-loop safety and governance for high-stakes enterprise forms. |
| **10** | 2:05 - 2:18 | Terminal showing official MCP Inspector Client | Command runs: `node scripts/run_mcp_inspector_client.js`. | Protocol version `2025-11-25`, 12 tools discovered, 8/8 stages passing. | Demonstrates real interoperability with the official Model Context Protocol TypeScript SDK. |
| **11** | 2:18 - 2:30 | Technical Status Badges | Close-up on Bedrock and MCP status badges in header. | Shows `Bedrock: Active (us-east-1)` and Streamable HTTP transport p50 of 25.96 ms. | Proves integration with Amazon Bedrock via Converse API and ultra-low transport overhead. |
| **12** | 2:30 - 2:45 | Benchmark Summary slide | Slide displays DynamicFormBench 150-trial matrix and pytest results. | 100% completion rate for FormPilot vs 12% for baseline. 166 passing automated tests. | Delivers rigorous empirical proof of technical efficacy and production readiness. |

---

## Technical Recording Guidelines

1. **Resolution:** 1920x1080 (1080p, 16:9).
2. **Audio:** High-clarity spoken audio. No synthetic robotic voice, no background ambient music.
3. **Cursor Visibility:** Enable smooth cursor highlight to guide judges to key UI elements.
4. **No Artificial Speedup:** Display real-time Playwright execution so judges observe actual DOM interactions.
5. **No AI Gimmicks:** Avoid glowing borders, purple mesh gradients, or floating particles.
