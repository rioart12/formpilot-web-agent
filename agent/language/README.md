# Personal Language Understanding (Step 9)

Personal Language Understanding is the conversational cognition layer of the Personal Cognitive Agent (PCA). It sits above PersonalBrain's planning and execution stages, converting raw conversational human speech - including Indonesian, English, casual dialect, slang particles, abbreviations, typos, and code-switching - into structured, canonical task models.

---

## 1. Core Principles

1. **Language as Human Intent, Not Code**: The agent understands human variation without forcing users to type rigid CLI syntax.
2. **Canonical Task Representation**: All natural utterances normalize to a language-independent `CanonicalTask`. Downstream execution operates strictly on structured intent, target entities, and constraints.
3. **Contextual & Deictic Grounding**: References such as *"yang tadi"* (recent session context), *"yang kemarin"* (prior experience memory), and *"yang biasa"* (confirmed user habits) resolve deterministically.
4. **Vocabulary Co-Evolution**: Slang and user-specific shorthand are initially recorded as `CANDIDATE` items in the User Model and only influence behavior with high confidence once `CONFIRMED`.
5. **Strict Security Invariants**: Destructive natural language commands (e.g., *"hapus folder backup"*, *"delete database"*) trigger mandatory user confirmation gates (`IRREVERSIBLE` risk, `NextAction.ASK`) and cannot be bypassed through colloquial or indirect language.

---

## 2. Pipeline Architecture

```text
User Natural Language Input
            ↓
    [TextNormalizer]
  - Discourse clitics ("dong", "deh", "nih")
  - Polite salutations ("bang", "kak", "mas")
  - Conversational particles ("gas", "kuy", "tolong")
  - Verbal affix canonicalization ("-in", "-kan")
  - Abbreviations ("yg" → "yang", "kmrn" → "kemaren")
  - Bounded typo corrections ("vscdoe" → "vscode", "githb" → "github")
            ↓
  [LanguageInterpreter]
  - Intent Classification (OPEN, SEARCH, FIND, READ, DOWNLOAD, MOVE, COPY, DELETE, CREATE, RUN, CHECK, COMPARE, NAVIGATE)
  - Entity Extraction (apps, websites, files, folders, queries)
  - Temporal & Contextual Reference Detection ("yang tadi", "yang kemarin", "yang biasa")
  - Compound Clause Splitting ("... terus ...", "... then ...")
            ↓
 [ContextEntityResolver]
  - Habitual grounding against UserModelService (confirmed preferences)
  - Temporal grounding against runtime context or ExperienceService
  - Desktop application discovery via ApplicationResolver
  - Filesystem path mappings (Downloads, Documents, Desktop, Workspace)
  - Vocabulary learning (CANDIDATE knowledge recording)
            ↓
       CanonicalTask
  (intent, target, entities, constraints, ambiguity, confidence, sub_tasks)
            ↓
     [PersonalBrain]
  (Planning → Capability Selection → Adaptive Execution → Verification)
```

---

## 3. Canonical Task Schema

| Field | Type | Description |
|---|---|---|
| `intent` | `CanonicalIntent` | 1 of 14 normalized actions (`OPEN`, `SEARCH`, `RUN`, `DELETE`, etc.) |
| `target` | `Optional[str]` | Primary target object or query |
| `raw_text` | `str` | Original user input |
| `normalized_text` | `str` | Cleaned text after abbreviation and typo normalization |
| `entities` | `List[CanonicalEntity]` | Structured entities with `entity_type` and `resolved_value` |
| `constraints` | `List[str]` | Operational limits and destinations (e.g., `destination:archive`) |
| `references` | `Dict[str, Any]` | Temporal (`yang_tadi`), habitual (`user_preference`), ownership (`user`) |
| `language` | `str` | Detected language (`en`, `id`, `mixed`) |
| `style` | `str` | Detected conversational style (`formal`, `casual`, `slang`, `mixed`) |
| `confidence` | `float` | Base interpretation confidence (0.0 to 1.0) |
| `ambiguity` | `bool` | Flagged when intent/target cannot be resolved with high confidence |
| `ambiguity_candidates` | `List[str]` | Alternative options presented for user clarification |
| `sub_tasks` | `List[Dict[str, Any]]` | Structured sub-goals parsed from compound sentences |

---

## 4. Integration with PCA Architecture

### A. Adaptive Controller Clarification (Rule E)
When an input contains ungrounded deictic references (e.g., *"bukain yang biasa"* without a saved preference) or ambiguous application names (e.g., *"open browser"* when multiple are installed), `CanonicalTask.ambiguity = True` triggers `NextAction.ASK` in the Adaptive Controller. The task enters `AWAITING_USER` status, prompting the user for clarification.

### B. Destructive Action Confirmation (Rule F)
Commands with `CanonicalIntent.DELETE` or destructive vernacular terms (e.g., *"hapus"*, *"format"*, *"rm"*) automatically mark the task with `risk_level = "IRREVERSIBLE"` and `confirmation_required = True`. The Adaptive Controller halts execution prior to any filesystem modification until explicit user confirmation is received.

### C. Semantic Capability Routing
PersonalBrain uses `CanonicalTask` intent and entities to select the appropriate capability:
- **`DesktopApp`**: Mapped from application entities or `OPEN` intent targeting local desktop software (e.g., *"bukain vscode dong"* → `desktop_app`).
- **`Filesystem`**: Mapped from file/folder entities or file operations (`FIND`, `READ`, `MOVE`, `COPY`, `DELETE`, `CREATE`).
- **`Terminal`**: Mapped from `RUN` intent targeting command-line tools, tests, or scripts (e.g., *"gas jalanin pytest di terminal"* → `terminal`).
- **`Browser`**: Mapped from web entities, URLs, or information queries (`SEARCH`, `DOWNLOAD`, `NAVIGATE`).

---

## 5. Examples

| Raw Input | Detected Style | Canonical Intent | Resolved Target | Routed Capability |
|---|---|---|---|---|
| `"Please open the browser and navigate to github.com"` | `formal` (en) | `OPEN` | `Browser` | `browser` |
| `"Tolong cari informasi paper AI terbaru"` | `formal` (id) | `SEARCH` | `informasi paper AI terbaru` | `browser` |
| `"bukain vscode dong"` | `casual` (id) | `OPEN` | `Visual Studio Code` | `desktop_app` |
| `"gas jalanin pytest di terminal"` | `slang` (id) | `RUN` | `pytest` | `terminal` |
| `"Tolong carikan file skripsi di folder dokumen"` | `formal` (id) | `SEARCH` | `file skripsi` (Folder: Documents) | `filesystem` |
| `"open browser terus search paper AI"` | `mixed` | `OPEN` + `SEARCH` | `Browser` + `paper AI` | `browser` (multi-subgoal) |
| `"buka yang tadi"` *(context: report.docx)* | `casual` (id) | `OPEN` | `report.docx` | `filesystem` |
| `"buka yang biasa buat coding"` *(pref: VS Code)* | `casual` (id) | `OPEN` | `Visual Studio Code` | `desktop_app` |
| `"hapus folder backup"` | `casual` (id) | `DELETE` | `folder backup` | **Confirmation Gate (Halt)** |
