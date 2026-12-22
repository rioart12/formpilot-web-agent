# PCA Capability Architecture & Execution Environments

This directory defines the execution capabilities of the **Personal Cognitive Agent (PCA)**. Each capability represents a bounded, auditable environment that the PersonalBrain orchestrates to achieve user goals.

---

## 1. Core Principles & Separation of Concerns

1. **Capabilities Do Not Call Each Other Directly**: Routing and coordination always flow through `PersonalBrain` and `CapabilityRegistry`.
2. **Ground Truth Verification**: Every capability execution returns both an action result and an empirical verification record observing real external state.
3. **Governance vs Action Safety**:
   - **Permission (Governance)**: Controls whether the agent is authorized to use a sensitive execution environment (e.g., launching desktop applications).
   - **Confirmation (Action Safety)**: Governs immediate approval for destructive or irreversible actions (e.g., file deletion, database drops).

---

## 2. Execution Environments

| Capability | Identifier | Status | Governance | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| **Browser** | `browser` | `AVAILABLE` | Default Granted | Web navigation, form filling, dynamic state discovery via FormPilot ASD engine. |
| **Filesystem** | `filesystem` | `AVAILABLE` | Default Granted (Sandboxed) | Controlled reading, writing, moving, searching, and hashing within configured sandbox roots. |
| **Terminal** | `terminal` | `AVAILABLE` | Default Granted (Sandboxed) | Bounded, safe command execution adhering to strict command policies and argument validation. |
| **Desktop App** | `desktop_app` | `AVAILABLE` (Windows) | Explicit Permission Required | Generic Windows application discovery, resolution, and safe execution with process observation. |

---

## 3. Desktop Application Integration (`desktop_app`)

Rather than hardcoding individual applications (e.g., separate capabilities for VS Code, Discord, Chrome, Spotify), PCA provides a generic `DesktopAppCapability` backed by an intelligent `ApplicationResolver`.

### Discovery Sources
On Windows platforms, `WindowsApplicationDiscovery` enumerates installed applications from native operating system sources:
- **Start Menu Shortcuts (`.lnk`)**: Scans `C:\ProgramData\Microsoft\Windows\Start Menu\Programs` and `%APPDATA%\Microsoft\Windows\Start Menu\Programs`, resolving target executables via Windows Shell COM interfaces (`WScript.Shell`).
- **Registry App Paths**: Enumerate registered executables under `HKLM\Software\Microsoft\Windows\CurrentVersion\App Paths` and `HKCU\Software\Microsoft\Windows\CurrentVersion\App Paths`.
- **Known System Executables**: System32 and platform tools (`notepad.exe`, `calc.exe`, `explorer.exe`, `msedge.exe`, etc.).

### Application Resolver & Scoring
The `ApplicationResolver` maps user natural language requests to discovered executables:
- **Alias Generation**: Generates acronyms (e.g. `vsc` for Visual Studio Code), lowercase stems (`code`, `calc`), spaceless names, and domain synonyms.
- **Normalization**: Strips command prefixes (`open`, `launch`, `run`, `start`) and extensions (`.exe`).
- **Scoring**:
  - Exact alias / stem match: `1.0`
  - Exact name match: `1.0`
  - Substring match: `0.75 - 0.8`
  - User Model preference boost: `+0.5`
- **Ambiguity Detection**: When multiple candidate applications match with near-equal scores (within 0.15 score threshold and score $\ge 0.7$), the resolver returns `status: "AMBIGUOUS"` alongside candidate choices.

---

## 4. Adaptive Controller & Ambiguity Resolution

When `ApplicationResolver` reports an `AMBIGUOUS` match (e.g. user says `"open browser"` and both Chrome and Edge are installed):
1. `PersonalBrain._stage_understand` flags `ambiguity_detected = True` with candidates.
2. The deterministic `AdaptiveController` triggers **Rule E (`NextAction.ASK`)**, moving the task into `TaskStatus.AWAITING_USER` and emitting a `USER_CLARIFICATION_REQUIRED` event.
3. Upon user clarification via `brain.clarify_task(task_id, choice)`:
   - Ambiguity is cleared.
   - The selected application is populated into the task's execution parameters.
   - The brain loop resumes deterministically and completes execution.

---

## 5. Security & Safety Invariants

1. **Strictly `shell=False`**: Process execution is invoked exclusively via argument vectors without a shell interpreter, preventing command injection.
2. **Forbidden Metacharacters**: Paths and arguments containing shell metacharacters (`&`, `|`, `;`, `>`, `<`, `` ` ``, `$`, `\n`, `\r`) are rejected with `SECURITY_VIOLATION`.
3. **Executable Extension Validation**: Only valid executable binaries (`.exe`, `.cmd`, `.bat`) are permitted.
4. **Pre/Post-Launch Process Observation**: Verifies process lifecycle using `psutil` (monitoring PID existence, CPU, memory, creation time) to confirm real execution ground truth.
5. **Test Isolation**: Supports dependency injection for process launchers, ensuring zero accidental process spawns during unit and integration test runs.
