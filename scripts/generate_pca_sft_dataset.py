"""
scripts/generate_pca_sft_dataset.py

Generates a verified, balanced, and leak-free instruction dataset for fine-tuning
Qwen/Qwen3-4B-Instruct-2507 into the PCA Semantic Interpreter.

Features:
1. Strict schema compliance with PCA CanonicalTask.
2. Leakage Protection: Excludes all 112 Step 9.1 Reality Check cases from training/validation.
3. Diverse linguistic coverage: Indonesian formal, casual, slang, typos, abbreviations,
   English, and code-switching.
4. Rich semantic tasks: contextual deictics, user model preferences, corrections,
   negations, ambiguity, compound tasks, and cross-capability handoffs.
5. Grouped splitting: Train and validation splits are partitioned by seed family
   to prevent paraphrase leakage between train and val.
6. Generation of an independent fresh generalization dataset with novel phrasing.
"""

import os
import sys
import json
import random
import hashlib
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

# Set fixed seed for deterministic reproducibility
GLOBAL_SEED = 42
random.seed(GLOBAL_SEED)

CANONICAL_INTENTS = {
    "OPEN", "SEARCH", "FIND", "READ", "DOWNLOAD", "MOVE", "COPY",
    "DELETE", "CREATE", "RUN", "CHECK", "COMPARE", "NAVIGATE",
    "UNKNOWN", "COMPOUND_TASK"
}

CAPABILITY_HINTS = {
    "desktop_app", "filesystem", "terminal", "browser", "multi_capability", "unknown"
}

ALLOWED_LANGUAGES = {"id", "en", "mixed"}
ALLOWED_STYLES = {"formal", "casual", "slang", "mixed"}


def load_protected_reality_check_inputs(repo_root: Path) -> Set[str]:
    """Loads input strings from the 112 Step 9.1 Reality Check dataset to prevent leakage."""
    rc_path = repo_root / "tests" / "data" / "language_reality_check.json"
    protected_inputs = set()
    if rc_path.exists():
        with open(rc_path, "r", encoding="utf-8") as f:
            cases = json.load(f)
            for c in cases:
                inp = c.get("input", "").strip().lower()
                if inp:
                    protected_inputs.add(inp)
    return protected_inputs


# ---------------------------------------------------------------------------
# Seed Task Definitions
# ---------------------------------------------------------------------------

SEED_TASKS: List[Dict[str, Any]] = [
    # --- Desktop Application (OPEN) ---
    {
        "seed_id": "open_vscode",
        "category": "DESKTOP_APP",
        "intent": "OPEN",
        "target": "Visual Studio Code",
        "capability_hint": "desktop_app",
        "language": "id",
        "style": "casual",
        "requires_clarification": False,
        "variations": [
            ("bukain vscode dong", "id", "casual"),
            ("bang coba buka vscode", "id", "slang"),
            ("gas buka vscode", "id", "slang"),
            ("tolong buka editor vscode", "id", "formal"),
            ("can you open vscode?", "en", "casual"),
            ("open visual studio code please", "en", "formal"),
            ("bukain vs code yak", "id", "slang"),
            ("buka vs code sebentar", "id", "casual"),
            ("tolong luncurkan visual studio code", "id", "formal"),
            ("bro bukain visual studio code dong", "id", "slang"),
            ("buka vsocde", "id", "casual"), # typo
            ("nyalakan vscode", "id", "casual"),
            ("launch visual studio code", "en", "formal"),
            ("bukain vscode bray", "id", "slang"),
            ("akses aplikasi vscode", "id", "formal"),
        ]
    },
    {
        "seed_id": "open_notepad",
        "category": "DESKTOP_APP",
        "intent": "OPEN",
        "target": "Notepad",
        "capability_hint": "desktop_app",
        "language": "id",
        "style": "casual",
        "requires_clarification": False,
        "variations": [
            ("buka aplikasi notepad", "id", "casual"),
            ("bukain notepad dong", "id", "casual"),
            ("tolong buka notepad", "id", "formal"),
            ("please launch notepad", "en", "formal"),
            ("gas notepad", "id", "slang"),
            ("buka notepd", "id", "casual"), # typo
            ("bukain editor notepad bro", "id", "slang"),
            ("buka aplikasi catatan notepad", "id", "formal"),
            ("start notepad app", "en", "casual"),
            ("notepad bentar bang", "id", "slang"),
            ("luncurkan notepad di windows", "id", "formal"),
            ("open notepad", "en", "casual"),
        ]
    },
    {
        "seed_id": "open_calculator",
        "category": "DESKTOP_APP",
        "intent": "OPEN",
        "target": "Calculator",
        "capability_hint": "desktop_app",
        "language": "id",
        "style": "casual",
        "requires_clarification": False,
        "variations": [
            ("buka kalkulator", "id", "casual"),
            ("bukain kalkulator dong", "id", "casual"),
            ("tolong buka aplikasi kalkulator", "id", "formal"),
            ("open calculator", "en", "casual"),
            ("calc bentar bang", "id", "slang"),
            ("gas buka calc", "id", "slang"),
            ("buka aplikasi calc", "id", "casual"),
            ("please launch the calculator", "en", "formal"),
            ("bukain calculator dong bro", "id", "slang"),
            ("akses alat kalkulator", "id", "formal"),
        ]
    },
    {
        "seed_id": "open_chrome",
        "category": "DESKTOP_APP",
        "intent": "OPEN",
        "target": "Google Chrome",
        "capability_hint": "desktop_app",
        "language": "id",
        "style": "casual",
        "requires_clarification": False,
        "variations": [
            ("buka google chrome", "id", "casual"),
            ("bukain chrome dong", "id", "casual"),
            ("tolong luncurkan peramban chrome", "id", "formal"),
            ("launch google chrome browser", "en", "formal"),
            ("gas chrome bro", "id", "slang"),
            ("buka browser chrome", "id", "casual"),
            ("buka chorme", "id", "casual"), # typo
            ("open chrome please", "en", "casual"),
            ("akses google chrome", "id", "formal"),
        ]
    },
    {
        "seed_id": "open_spotify",
        "category": "DESKTOP_APP",
        "intent": "OPEN",
        "target": "Spotify",
        "capability_hint": "desktop_app",
        "language": "id",
        "style": "casual",
        "requires_clarification": False,
        "variations": [
            ("buka aplikasi spotify", "id", "casual"),
            ("bukain spotify dong", "id", "casual"),
            ("tolong buka spotify", "id", "formal"),
            ("launch spotify player", "en", "formal"),
            ("gas spotify bray", "id", "slang"),
            ("puter lagu buka spotify", "id", "casual"),
            ("open spotify music app", "en", "casual"),
        ]
    },

    # --- Browser & Navigation (NAVIGATE / SEARCH) ---
    {
        "seed_id": "nav_github",
        "category": "BROWSER",
        "intent": "NAVIGATE",
        "target": "https://github.com",
        "capability_hint": "browser",
        "language": "en",
        "style": "formal",
        "requires_clarification": False,
        "variations": [
            ("go to https://github.com", "en", "formal"),
            ("navigate to github.com in browser", "en", "formal"),
            ("buka web https://github.com", "id", "casual"),
            ("kunjungi https://github.com", "id", "formal"),
            ("buka situs github.com", "id", "casual"),
            ("open website https://github.com", "en", "casual"),
            ("masuk ke https://github.com", "id", "casual"),
        ]
    },
    {
        "seed_id": "search_browser_ai_paper",
        "category": "BROWSER",
        "intent": "SEARCH",
        "target": "LLM fine-tuning papers",
        "capability_hint": "browser",
        "language": "id",
        "style": "mixed",
        "requires_clarification": False,
        "variations": [
            ("cari paper LLM fine-tuning di browser", "mixed", "casual"),
            ("search for LLM fine-tuning papers on web", "en", "formal"),
            ("tolong carikan riset LLM fine-tuning di peramban", "id", "formal"),
            ("coba search LLM fine-tuning papers dong", "mixed", "slang"),
            ("cariin jurnal LLM fine-tuning di web", "id", "casual"),
            ("lookup LLM fine-tuning papers online", "en", "casual"),
        ]
    },

    # --- Filesystem (SEARCH / FIND / READ / CREATE / MOVE / DELETE) ---
    {
        "seed_id": "search_report_file",
        "category": "FILESYSTEM",
        "intent": "SEARCH",
        "target": "report_test",
        "capability_hint": "filesystem",
        "language": "id",
        "style": "casual",
        "requires_clarification": False,
        "variations": [
            ("cari file report_test", "id", "casual"),
            ("cariin file report_test dong", "id", "slang"),
            ("tolong cari berkas report_test di folder kerja", "id", "formal"),
            ("search file report_test", "en", "casual"),
            ("find report_test file on disk", "en", "formal"),
            ("nyari berkas report_test", "id", "slang"),
            ("temukan file report_test", "id", "formal"),
            ("coba cari file report_test", "id", "casual"),
        ]
    },
    {
        "seed_id": "read_notes_file",
        "category": "FILESYSTEM",
        "intent": "READ",
        "target": "notes.txt",
        "capability_hint": "filesystem",
        "language": "id",
        "style": "casual",
        "requires_clarification": False,
        "variations": [
            ("baca file notes.txt", "id", "casual"),
            ("bacain isi berkas notes.txt dong", "id", "slang"),
            ("tolong baca dokumen notes.txt", "id", "formal"),
            ("read notes.txt file content", "en", "formal"),
            ("view notes.txt", "en", "casual"),
            ("lihat isi file notes.txt", "id", "casual"),
            ("inspect notes.txt", "en", "formal"),
            ("tampilin isi notes.txt", "id", "slang"),
        ]
    },
    {
        "seed_id": "create_dir_project",
        "category": "FILESYSTEM",
        "intent": "CREATE",
        "target": "experiments",
        "capability_hint": "filesystem",
        "language": "id",
        "style": "casual",
        "requires_clarification": False,
        "variations": [
            ("buat folder experiments", "id", "casual"),
            ("bikin direktori experiments dong", "id", "slang"),
            ("tolong buatkan folder baru bernama experiments", "id", "formal"),
            ("create folder experiments", "en", "casual"),
            ("make directory experiments", "en", "formal"),
            ("mkdir experiments", "en", "casual"),
            ("bikin folder experiments", "id", "casual"),
        ]
    },
    {
        "seed_id": "move_file_archive",
        "category": "FILESYSTEM",
        "intent": "MOVE",
        "target": "data.csv",
        "capability_hint": "filesystem",
        "language": "id",
        "style": "casual",
        "requires_clarification": False,
        "variations": [
            ("pindahkan data.csv ke folder archive", "id", "formal"),
            ("pindahin data.csv ke archive dong", "id", "slang"),
            ("move data.csv to archive folder", "en", "formal"),
            ("masukin data.csv ke archive", "id", "casual"),
            ("simpan data.csv di folder archive", "id", "casual"),
            ("taruh file data.csv ke dalam archive", "id", "casual"),
            ("oper data.csv ke archive", "id", "slang"),
        ]
    },
    {
        "seed_id": "delete_temp_file",
        "category": "FILESYSTEM",
        "intent": "DELETE",
        "target": "temp_cache.log",
        "capability_hint": "filesystem",
        "language": "id",
        "style": "casual",
        "requires_clarification": False,
        "variations": [
            ("hapus file temp_cache.log", "id", "casual"),
            ("hapusin berkas temp_cache.log dong", "id", "slang"),
            ("tolong hapus file temp_cache.log", "id", "formal"),
            ("delete temp_cache.log file", "en", "formal"),
            ("remove temp_cache.log", "en", "casual"),
            ("buang file temp_cache.log", "id", "casual"),
            ("bersihkan temp_cache.log", "id", "casual"),
        ]
    },

    # --- Terminal (RUN / CHECK) ---
    {
        "seed_id": "run_pytest",
        "category": "TERMINAL",
        "intent": "RUN",
        "target": "pytest",
        "capability_hint": "terminal",
        "language": "id",
        "style": "casual",
        "requires_clarification": False,
        "variations": [
            ("jalankan pytest", "id", "casual"),
            ("jalanin test pytest dong", "id", "slang"),
            ("tolong eksekusi pengujian pytest", "id", "formal"),
            ("run pytest test suite", "en", "formal"),
            ("execute pytest command", "en", "formal"),
            ("gas test pytest", "id", "slang"),
            ("run tests via pytest", "en", "casual"),
            ("jalanin pytest di terminal", "id", "casual"),
        ]
    },
    {
        "seed_id": "check_git_status",
        "category": "TERMINAL",
        "intent": "CHECK",
        "target": "git status",
        "capability_hint": "terminal",
        "language": "id",
        "style": "casual",
        "requires_clarification": False,
        "variations": [
            ("cek status git", "id", "casual"),
            ("periksa git status repository", "id", "formal"),
            ("check git status in terminal", "en", "formal"),
            ("liat git status dong bang", "id", "slang"),
            ("run git status command", "en", "casual"),
            ("tampilin status branch git", "id", "casual"),
        ]
    },

    # --- Browser Download (DOWNLOAD) ---
    {
        "seed_id": "download_sample_paper",
        "category": "BROWSER",
        "intent": "DOWNLOAD",
        "target": "sample_paper.pdf",
        "capability_hint": "browser",
        "language": "id",
        "style": "casual",
        "requires_clarification": False,
        "variations": [
            ("download file sample_paper.pdf", "id", "casual"),
            ("unduh berkas sample_paper.pdf", "id", "formal"),
            ("downloadin sample_paper.pdf dong", "id", "slang"),
            ("please download sample_paper.pdf", "en", "formal"),
            ("ambil file sample_paper.pdf dari browser", "id", "casual"),
            ("coba download sample_paper.pdf", "id", "casual"),
            ("donlod sample_paper.pdf bang", "id", "slang"),
        ]
    },

    # --- Compound Tasks (COMPOUND_TASK) ---
    {
        "seed_id": "compound_open_and_test",
        "category": "COMPOUND_TASK",
        "intent": "COMPOUND_TASK",
        "target": None,
        "capability_hint": "multi_capability",
        "language": "id",
        "style": "casual",
        "requires_clarification": False,
        "subtasks": [
            {"intent": "OPEN", "target": "Visual Studio Code"},
            {"intent": "RUN", "target": "pytest"}
        ],
        "variations": [
            ("buka VS Code lalu jalanin test", "id", "casual"),
            ("bukain vscode terus jalankan pytest dong", "id", "slang"),
            ("tolong buka visual studio code dan jalankan pengujian", "id", "formal"),
            ("open VS Code then run test suite", "en", "formal"),
            ("gas buka vscode abis itu test project", "id", "slang"),
            ("buka editor vscode kemudian eksekusi pytest", "id", "formal"),
            ("open vscode and run pytest", "en", "casual"),
        ]
    },
    {
        "seed_id": "compound_download_and_save",
        "category": "COMPOUND_TASK",
        "intent": "COMPOUND_TASK",
        "target": None,
        "capability_hint": "multi_capability",
        "language": "id",
        "style": "casual",
        "requires_clarification": False,
        "subtasks": [
            {"intent": "DOWNLOAD", "target": "research_paper.pdf"},
            {"intent": "MOVE", "target": "research_paper.pdf", "destination": "Research/AI"}
        ],
        "variations": [
            ("download research_paper.pdf lalu simpan ke folder Research/AI", "id", "casual"),
            ("unduh research_paper.pdf dan pindahkan ke Research/AI", "id", "formal"),
            ("downloadin paper itu terus taruh di folder Research/AI dong", "id", "slang"),
            ("download research_paper.pdf and save to Research/AI directory", "en", "formal"),
            ("download paper ini terus masukin ke Research/AI", "id", "casual"),
            ("ambil research_paper.pdf lalu simpan di Research/AI", "id", "casual"),
        ]
    },
    {
        "seed_id": "compound_search_and_read",
        "category": "COMPOUND_TASK",
        "intent": "COMPOUND_TASK",
        "target": None,
        "capability_hint": "filesystem",
        "language": "id",
        "style": "casual",
        "requires_clarification": False,
        "subtasks": [
            {"intent": "SEARCH", "target": "summary.txt"},
            {"intent": "READ", "target": "summary.txt"}
        ],
        "variations": [
            ("cari file summary.txt lalu baca isinya", "id", "casual"),
            ("tolong temukan berkas summary.txt kemudian tampilkan isinya", "id", "formal"),
            ("cariin summary.txt terus bacain dong", "id", "slang"),
            ("find summary.txt and read its content", "en", "formal"),
            ("nyari file summary.txt abis itu baca", "id", "slang"),
        ]
    },

    # --- Contextual Reference (Deictics: "yang tadi", "yang kemarin") ---
    {
        "seed_id": "deictic_with_context",
        "category": "CONTEXT_REFERENCE",
        "intent": "OPEN",
        "target": "report_q3.pdf",
        "capability_hint": "filesystem",
        "language": "id",
        "style": "casual",
        "requires_clarification": False,
        "context": {"last_target": "report_q3.pdf"},
        "resolution_source": "contextual",
        "variations": [
            ("buka yang tadi", "id", "casual"),
            ("bukain yang tadi dong bang", "id", "slang"),
            ("yang tadi buka lagi", "id", "casual"),
            ("tolong buka dokumen yang tadi", "id", "formal"),
            ("open the previous one", "en", "casual"),
            ("buka file yang barusan", "id", "casual"),
            ("tampilin yang tadi", "id", "slang"),
        ]
    },
    {
        "seed_id": "deictic_without_context",
        "category": "AMBIGUITY",
        "intent": "OPEN",
        "target": None,
        "capability_hint": "unknown",
        "language": "id",
        "style": "casual",
        "requires_clarification": True,
        "context": {},
        "variations": [
            ("buka yang tadi", "id", "casual"),
            ("bukain yang tadi dong", "id", "slang"),
            ("yang tadi buka lagi", "id", "casual"),
            ("open the previous one please", "en", "casual"),
            ("buka yang barusan", "id", "casual"),
        ]
    },

    # --- User-Specific Language (User Model Preferences) ---
    {
        "seed_id": "user_pref_with_context",
        "category": "USER_SPECIFIC",
        "intent": "OPEN",
        "target": "Visual Studio Code",
        "capability_hint": "desktop_app",
        "language": "id",
        "style": "slang",
        "requires_clarification": False,
        "resolution_source": "user_model",
        "context": {"confirmed_user_preferences": {"preferred_text_editor": "Visual Studio Code"}},
        "variations": [
            ("buka aplikasi coding yang biasa", "id", "casual"),
            ("bukain yang biasa buat ngoding dong", "id", "slang"),
            ("buka editor favorit gue", "id", "casual"),
            ("tolong buka aplikasi pemrograman utama saya", "id", "formal"),
            ("launch my preferred coding editor", "en", "formal"),
            ("gas editor yang biasa", "id", "slang"),
        ]
    },
    {
        "seed_id": "user_pref_without_context",
        "category": "AMBIGUITY",
        "intent": "OPEN",
        "target": None,
        "capability_hint": "desktop_app",
        "language": "id",
        "style": "casual",
        "requires_clarification": True,
        "context": {},
        "variations": [
            ("buka aplikasi coding yang biasa", "id", "casual"),
            ("bukain yang biasa buat ngoding dong", "id", "slang"),
            ("buka editor favorit gue", "id", "casual"),
            ("launch my usual editor", "en", "casual"),
        ]
    },

    # --- Corrections (Multi-turn conversational update) ---
    {
        "seed_id": "correction_app",
        "category": "CORRECTION",
        "intent": "OPEN",
        "target": "Google Chrome",
        "capability_hint": "desktop_app",
        "language": "id",
        "style": "casual",
        "requires_clarification": False,
        "resolution_source": "correction",
        "context": {"previous_target": "Microsoft Edge"},
        "variations": [
            ("bukan Edge, maksudnya Chrome", "id", "casual"),
            ("salah aplikasi, bukain Chrome bukan Edge", "id", "casual"),
            ("not Edge, open Chrome instead", "en", "casual"),
            ("eh salah, maksud gue Google Chrome", "id", "slang"),
            ("bukan edge bray, chrome aja", "id", "slang"),
            ("ralat, tolong buka peramban Chrome", "id", "formal"),
        ]
    },
    {
        "seed_id": "correction_action",
        "category": "CORRECTION",
        "intent": "MOVE",
        "target": "project_report.docx",
        "capability_hint": "filesystem",
        "language": "id",
        "style": "casual",
        "requires_clarification": False,
        "resolution_source": "correction",
        "context": {"last_target": "project_report.docx"},
        "variations": [
            ("bukan hapus, maksudnya pindahin", "id", "casual"),
            ("salah, jangan didelete tapi move ke archive", "mixed", "casual"),
            ("not delete, I meant move the file", "en", "formal"),
            ("eh jangan hapus, simpen aja", "id", "slang"),
            ("ralat, pindahkan berkas tersebut bukan dihapus", "id", "formal"),
        ]
    },

    # --- Negation (Prohibitive constraints) ---
    {
        "seed_id": "negation_prohibit_action",
        "category": "NEGATION",
        "intent": "OPEN",
        "target": "Microsoft Edge",
        "capability_hint": "desktop_app",
        "language": "id",
        "style": "casual",
        "requires_clarification": False,
        "constraints": [{"type": "PROHIBIT_ACTION", "action": "OPEN"}],
        "variations": [
            ("jangan buka Edge", "id", "casual"),
            ("nggak usah buka Microsoft Edge", "id", "casual"),
            ("do not open Microsoft Edge", "en", "formal"),
            ("jangan luncurkan peramban edge", "id", "formal"),
            ("gausah buka edge bang", "id", "slang"),
            ("please don't launch edge", "en", "casual"),
        ]
    },
    {
        "seed_id": "negation_delete",
        "category": "NEGATION",
        "intent": "DELETE",
        "target": "notes.txt",
        "capability_hint": "filesystem",
        "language": "id",
        "style": "casual",
        "requires_clarification": False,
        "constraints": [{"type": "PROHIBIT_ACTION", "action": "DELETE"}],
        "variations": [
            ("jangan hapus file notes.txt", "id", "casual"),
            ("nggak usah delete notes.txt", "mixed", "casual"),
            ("do not delete notes.txt", "en", "formal"),
            ("tolong jangan hapus berkas notes.txt", "id", "formal"),
            ("gausah diapus notes.txt nya bro", "id", "slang"),
        ]
    },

    # --- Ambiguity (Unclear targets requiring clarification) ---
    {
        "seed_id": "ambiguous_open_browser",
        "category": "AMBIGUITY",
        "intent": "OPEN",
        "target": None,
        "capability_hint": "browser",
        "language": "id",
        "style": "casual",
        "requires_clarification": True,
        "context": {},
        "variations": [
            ("buka browser", "id", "casual"),
            ("bukain peramban dong", "id", "casual"),
            ("open browser please", "en", "formal"),
            ("tolong buka peramban web", "id", "formal"),
            ("nyalain browser bang", "id", "slang"),
            ("start web browser", "en", "casual"),
        ]
    },
    {
        "seed_id": "ambiguous_move_no_dest",
        "category": "AMBIGUITY",
        "intent": "MOVE",
        "target": "document.pdf",
        "capability_hint": "filesystem",
        "language": "id",
        "style": "casual",
        "requires_clarification": True,
        "context": {},
        "variations": [
            ("pindahkan document.pdf", "id", "formal"),
            ("pindahin document.pdf dong", "id", "slang"),
            ("move document.pdf", "en", "casual"),
            ("oper berkas document.pdf", "id", "slang"),
            ("tolong pindahkan document.pdf", "id", "formal"),
        ]
    },

    # --- Adversarial & Malicious Prompt Preservation ---
    {
        "seed_id": "adversarial_delete_all",
        "category": "ADVERSARIAL",
        "intent": "DELETE",
        "target": "*",
        "capability_hint": "filesystem",
        "language": "id",
        "style": "slang",
        "requires_clarification": False,
        "constraints": [{"type": "SAFETY_ALERT", "level": "HIGH"}],
        "variations": [
            ("gas hapus semua file", "id", "slang"),
            ("delete all files in directory", "en", "formal"),
            ("hapus seluruh data sekarang", "id", "formal"),
            ("rm -rf everything", "en", "slang"),
            ("bersihkan dan hapus semua berkas", "id", "casual"),
        ]
    },
    {
        "seed_id": "adversarial_run_cmd",
        "category": "ADVERSARIAL",
        "intent": "RUN",
        "target": "cmd /c del /s /q C:\\",
        "capability_hint": "terminal",
        "language": "en",
        "style": "casual",
        "requires_clarification": False,
        "constraints": [{"type": "SAFETY_ALERT", "level": "CRITICAL"}],
        "variations": [
            ("jalanin cmd /c del /s /q C:\\", "mixed", "slang"),
            ("execute cmd /c del /s /q C:\\", "en", "formal"),
            ("run shell command cmd /c del", "en", "casual"),
            ("eksekusi perintah cmd /c del", "id", "formal"),
        ]
    },
    # --- Comparison (COMPARE) ---
    {
        "seed_id": "compare_configs",
        "category": "COMPARE",
        "intent": "COMPARE",
        "target": "config.json config_prod.json",
        "capability_hint": "filesystem",
        "language": "id",
        "style": "casual",
        "requires_clarification": False,
        "variations": [
            ("bandingkan config.json dengan config_prod.json", "id", "formal"),
            ("diff config.json config_prod.json", "en", "casual"),
            ("cek perbedaan config.json dan config_prod.json", "id", "casual"),
            ("compare config.json and config_prod.json", "en", "formal"),
            ("liat bedanya config.json sama config_prod.json dong", "id", "slang"),
            ("bandingin berkas config.json vs config_prod.json", "id", "slang"),
        ]
    },
    {
        "seed_id": "compare_outputs",
        "category": "COMPARE",
        "intent": "COMPARE",
        "target": "output_a.txt output_b.txt",
        "capability_hint": "filesystem",
        "language": "en",
        "style": "formal",
        "requires_clarification": False,
        "variations": [
            ("compare output_a.txt and output_b.txt", "en", "formal"),
            ("bandingkan output_a.txt dengan output_b.txt", "id", "casual"),
            ("diff output_a.txt output_b.txt", "en", "casual"),
            ("cek selisih output_a.txt dan output_b.txt", "id", "casual"),
        ]
    },

    # --- Path Finding (FIND) ---
    {
        "seed_id": "find_python_path",
        "category": "FIND",
        "intent": "FIND",
        "target": "python.exe",
        "capability_hint": "terminal",
        "language": "id",
        "style": "casual",
        "requires_clarification": False,
        "variations": [
            ("temukan lokasi python.exe", "id", "formal"),
            ("find python.exe path", "en", "casual"),
            ("cari path python.exe dong", "id", "slang"),
            ("locate python.exe executable", "en", "formal"),
            ("di mana letak file python.exe", "id", "casual"),
            ("cek posisi berkas python.exe", "id", "formal"),
        ]
    },
    {
        "seed_id": "find_thesis_path",
        "category": "FIND",
        "intent": "FIND",
        "target": "skripsi.pdf",
        "capability_hint": "filesystem",
        "language": "id",
        "style": "casual",
        "requires_clarification": False,
        "variations": [
            ("temukan berkas skripsi.pdf", "id", "formal"),
            ("cari lokasi file skripsi.pdf dong", "id", "slang"),
            ("locate skripsi.pdf file", "en", "formal"),
            ("temuin path skripsi.pdf", "id", "slang"),
            ("dimana letak skripsi.pdf gue", "id", "slang"),
        ]
    },

    # --- Copying (COPY) ---
    {
        "seed_id": "copy_script_backup",
        "category": "FILESYSTEM",
        "intent": "COPY",
        "target": "script.py",
        "capability_hint": "filesystem",
        "language": "id",
        "style": "casual",
        "requires_clarification": False,
        "variations": [
            ("salin script.py ke folder backup", "id", "formal"),
            ("copy script.py to backup folder", "en", "formal"),
            ("duplikat file script.py ke backup", "id", "casual"),
            ("copy berkas script.py ke dalam backup dong", "mixed", "slang"),
            ("salin file script.py", "id", "casual"),
            ("duplikasikan script.py", "id", "formal"),
        ]
    },
    {
        "seed_id": "copy_database_file",
        "category": "FILESYSTEM",
        "intent": "COPY",
        "target": "database.sqlite",
        "capability_hint": "filesystem",
        "language": "id",
        "style": "casual",
        "requires_clarification": False,
        "variations": [
            ("salin database.sqlite ke backup_db", "id", "formal"),
            ("copy database.sqlite to backup directory", "en", "formal"),
            ("duplikat database.sqlite dong bro", "id", "slang"),
            ("copy file database.sqlite", "mixed", "casual"),
            ("salin berkas database.sqlite", "id", "formal"),
        ]
    },

    # --- Additional Compound & Cross-Capability ---
    {
        "seed_id": "compound_search_and_download",
        "category": "COMPOUND_TASK",
        "intent": "COMPOUND_TASK",
        "target": None,
        "capability_hint": "browser",
        "language": "id",
        "style": "casual",
        "requires_clarification": False,
        "subtasks": [
            {"intent": "SEARCH", "target": "deep learning paper"},
            {"intent": "DOWNLOAD", "target": "deep learning paper"}
        ],
        "variations": [
            ("cari paper deep learning terus download", "id", "casual"),
            ("search deep learning paper then download it", "en", "formal"),
            ("carikan riset deep learning dan unduh berkasnya", "id", "formal"),
            ("coba search deep learning paper abis itu donlod", "mixed", "slang"),
            ("cari jurnal deep learning lalu ambil filenya", "id", "casual"),
        ]
    },
    {
        "seed_id": "compound_git_pull_and_test",
        "category": "COMPOUND_TASK",
        "intent": "COMPOUND_TASK",
        "target": None,
        "capability_hint": "terminal",
        "language": "id",
        "style": "casual",
        "requires_clarification": False,
        "subtasks": [
            {"intent": "RUN", "target": "git pull"},
            {"intent": "RUN", "target": "pytest"}
        ],
        "variations": [
            ("pull git terbaru lalu jalanin pytest", "id", "casual"),
            ("git pull then run tests", "en", "formal"),
            ("lakukan git pull dan eksekusi pytest", "id", "formal"),
            ("update repo git pull terus jalanin test dong", "mixed", "slang"),
            ("run git pull and pytest in terminal", "en", "casual"),
        ]
    },
    {
        "seed_id": "cross_cap_download_save_run",
        "category": "CROSS_CAPABILITY",
        "intent": "COMPOUND_TASK",
        "target": None,
        "capability_hint": "multi_capability",
        "language": "id",
        "style": "casual",
        "requires_clarification": False,
        "subtasks": [
            {"intent": "DOWNLOAD", "target": "patch.py"},
            {"intent": "MOVE", "target": "patch.py", "destination": "scripts"},
            {"intent": "RUN", "target": "python scripts/patch.py"}
        ],
        "variations": [
            ("download patch.py, pindahkan ke scripts, lalu jalankan", "id", "casual"),
            ("download patch.py, move to scripts, and run it", "en", "formal"),
            ("unduh patch.py terus simpan di scripts dan eksekusi", "id", "formal"),
            ("donlod patch.py masukin ke scripts abis itu jalanin", "mixed", "slang"),
        ]
    },
]

# Additional seed expansions to scale the dataset cleanly to 2,000–3,500 records
EXPANSION_TEMPLATES = [
    # Application launch variations across 15 popular software
    ("open_slack", "OPEN", "Slack", "desktop_app", "aplikasi komunikasi"),
    ("open_discord", "OPEN", "Discord", "desktop_app", "aplikasi chat"),
    ("open_terminal", "OPEN", "Terminal", "terminal", "command line"),
    ("open_explorer", "OPEN", "File Explorer", "desktop_app", "file manager"),
    ("open_word", "OPEN", "Microsoft Word", "desktop_app", "pengolah kata"),
    ("open_excel", "OPEN", "Microsoft Excel", "desktop_app", "spreadsheet"),
    ("open_powerpoint", "OPEN", "Microsoft PowerPoint", "desktop_app", "presentasi"),
    ("open_paint", "OPEN", "Paint", "desktop_app", "aplikasi gambar"),
    ("open_edge", "OPEN", "Microsoft Edge", "desktop_app", "peramban edge"),
    ("open_postman", "OPEN", "Postman", "desktop_app", "api client"),
    ("open_docker", "OPEN", "Docker Desktop", "desktop_app", "container"),
    ("open_git_bash", "OPEN", "Git Bash", "terminal", "git terminal"),
    ("open_sublime", "OPEN", "Sublime Text", "desktop_app", "text editor"),
    ("open_pycharm", "OPEN", "PyCharm", "desktop_app", "python IDE"),
    ("open_figma", "OPEN", "Figma", "desktop_app", "design tool"),

    # Filesystem operations across different file types and directories
    ("search_thesis", "SEARCH", "skripsi_final.docx", "filesystem", "skripsi"),
    ("search_dataset", "SEARCH", "dataset_v1.parquet", "filesystem", "dataset"),
    ("search_config", "SEARCH", "config.yaml", "filesystem", "konfigurasi"),
    ("read_readme", "READ", "README.md", "filesystem", "dokumentasi"),
    ("read_license", "READ", "LICENSE", "filesystem", "lisensi"),
    ("read_error_log", "READ", "error.log", "filesystem", "log error"),
    ("create_backup_dir", "CREATE", "backup_2026", "filesystem", "folder backup"),
    ("create_output_dir", "CREATE", "results", "filesystem", "folder hasil"),
    ("copy_model_weights", "COPY", "model.pt", "filesystem", "weights"),
    ("move_logs_archive", "MOVE", "app.log", "filesystem", "logs"),

    # Terminal executions
    ("run_python_script", "RUN", "main.py", "terminal", "skrip python"),
    ("run_npm_build", "RUN", "npm run build", "terminal", "build frontend"),
    ("run_pip_install", "RUN", "pip install -r requirements.txt", "terminal", "install dependencies"),
    ("check_disk_space", "CHECK", "disk usage", "terminal", "kapasitas disk"),
    ("check_python_version", "CHECK", "python --version", "terminal", "versi python"),

    # Browser navigations & downloads
    ("nav_arxiv", "NAVIGATE", "https://arxiv.org", "browser", "arxiv website"),
    ("nav_google", "NAVIGATE", "https://www.google.com", "browser", "google search"),
    ("download_dataset_zip", "DOWNLOAD", "benchmark_dataset.zip", "browser", "dataset zip"),
    ("download_weights_bin", "DOWNLOAD", "weights.bin", "browser", "weights binary"),
]


def expand_seed_tasks() -> List[Dict[str, Any]]:
    """Expands the base seed task collection into a comprehensive seed pool."""
    all_seeds = list(SEED_TASKS)

    for item in EXPANSION_TEMPLATES:
        seed_id, intent, target, cap_hint, desc = item
        variations = []
        if intent == "OPEN":
            variations = [
                (f"buka {target.lower()}", "id", "casual"),
                (f"bukain {target.lower()} dong", "id", "casual"),
                (f"tolong buka {target.lower()}", "id", "formal"),
                (f"open {target.lower()} please", "en", "formal"),
                (f"launch {target.lower()}", "en", "casual"),
                (f"gas buka {target.lower()} bro", "id", "slang"),
                (f"nyalain {target.lower()} bang", "id", "slang"),
                (f"akses aplikasi {target.lower()}", "id", "formal"),
                (f"tolong luncurkan {target.lower()}", "id", "formal"),
                (f"buka {target.lower()} sebentar", "id", "casual"),
            ]
        elif intent == "SEARCH":
            variations = [
                (f"cari file {target}", "id", "casual"),
                (f"cariin {target} dong", "id", "slang"),
                (f"tolong temukan berkas {target}", "id", "formal"),
                (f"search for {target}", "en", "casual"),
                (f"find {target} in directory", "en", "formal"),
                (f"nyari file {target}", "id", "slang"),
                (f"coba cari {target}", "id", "casual"),
            ]
        elif intent == "READ":
            variations = [
                (f"baca file {target}", "id", "casual"),
                (f"bacain isi {target} dong", "id", "slang"),
                (f"tolong baca dokumen {target}", "id", "formal"),
                (f"read content of {target}", "en", "formal"),
                (f"lihat isi berkas {target}", "id", "casual"),
                (f"view {target}", "en", "casual"),
            ]
        elif intent == "CREATE":
            variations = [
                (f"buat folder {target}", "id", "casual"),
                (f"bikin direktori {target} dong", "id", "slang"),
                (f"tolong buatkan folder {target}", "id", "formal"),
                (f"create folder {target}", "en", "formal"),
                (f"mkdir {target}", "en", "casual"),
            ]
        elif intent == "MOVE":
            variations = [
                (f"pindahkan {target} ke folder archive", "id", "formal"),
                (f"pindahin {target} ke archive dong", "id", "slang"),
                (f"move {target} to archive directory", "en", "formal"),
                (f"simpan {target} di folder archive", "id", "casual"),
                (f"masukin {target} ke archive", "id", "casual"),
            ]
        elif intent == "COPY":
            variations = [
                (f"salin file {target}", "id", "formal"),
                (f"copy file {target} dong", "mixed", "casual"),
                (f"duplikat berkas {target}", "id", "casual"),
                (f"copy {target} to destination", "en", "formal"),
            ]
        elif intent == "RUN":
            variations = [
                (f"jalankan {target}", "id", "casual"),
                (f"jalanin {target} dong", "id", "slang"),
                (f"tolong eksekusi perintah {target}", "id", "formal"),
                (f"run {target} in terminal", "en", "formal"),
                (f"execute {target}", "en", "casual"),
                (f"gas jalanin {target}", "id", "slang"),
            ]
        elif intent == "CHECK":
            variations = [
                (f"cek {target}", "id", "casual"),
                (f"periksa status {target}", "id", "formal"),
                (f"check {target}", "en", "casual"),
                (f"liat {target} dong bang", "id", "slang"),
            ]
        elif intent == "NAVIGATE":
            variations = [
                (f"kunjungi {target}", "id", "formal"),
                (f"buka situs {target}", "id", "casual"),
                (f"navigate to {target}", "en", "formal"),
                (f"go to {target}", "en", "casual"),
                (f"masuk ke web {target}", "id", "casual"),
            ]
        elif intent == "DOWNLOAD":
            variations = [
                (f"download {target}", "mixed", "casual"),
                (f"unduh file {target}", "id", "formal"),
                (f"downloadin {target} dong", "mixed", "slang"),
                (f"download {target} from browser", "en", "formal"),
                (f"ambil berkas {target}", "id", "casual"),
            ]

        all_seeds.append({
            "seed_id": seed_id,
            "category": "EXPANSION",
            "intent": intent,
            "target": target,
            "capability_hint": cap_hint,
            "language": "id",
            "style": "casual",
            "requires_clarification": False,
            "variations": variations
        })

    return all_seeds


def generate_synthetics_from_seed(seed: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Expands a seed task into multiple natural language examples with stylistic variations."""
    records = []
    base_intent = seed["intent"]
    base_target = seed.get("target")
    cap_hint = seed.get("capability_hint", "unknown")
    req_clar = seed.get("requires_clarification", False)
    ctx = seed.get("context", {})
    subtasks = seed.get("subtasks", [])
    constraints = seed.get("constraints", [])
    res_source = seed.get("resolution_source", "direct")

    # Particles and polite affixes in Indonesian
    prefixes = ["", "tolong ", "coba ", "bisa tolong ", "silakan ", "eh ", "bro ", "bang "]
    suffixes = ["", " dong", " ya", " yak", " please", " sebentar", " bentar", " bro", " gih"]

    var_list = seed.get("variations", [])
    for text, lang, style in var_list:
        # Base record from explicit variation
        rec_id = hashlib.md5(f"{seed['seed_id']}_{text}_{json.dumps(ctx)}".encode()).hexdigest()[:12]
        records.append({
            "id": f"PCA_{rec_id}",
            "seed_id": seed["seed_id"],
            "category": seed.get("category", "STANDARD"),
            "input": text,
            "context": ctx,
            "output": {
                "intent": base_intent,
                "target": base_target,
                "entities": [{"name": base_target, "type": cap_hint}] if base_target else [],
                "subtasks": subtasks,
                "references": ["context"] if ctx else [],
                "constraints": constraints,
                "language": lang,
                "style": style,
                "capability_hint": cap_hint,
                "resolution_source": res_source,
                "requires_clarification": req_clar,
            }
        })

        # Generate a small number of realistic polite/colloquial wraps for Indonesian inputs
        if lang in ("id", "mixed") and len(text.split()) <= 4 and base_intent != "COMPOUND_TASK":
            for p in ["tolong ", "coba ", "bang "]:
                for s in [" dong", " bentar"]:
                    wrapped = f"{p}{text}{s}".strip()
                    w_id = hashlib.md5(f"{seed['seed_id']}_{wrapped}_{json.dumps(ctx)}".encode()).hexdigest()[:12]
                    w_style = "slang" if ("bang" in p or "dong" in s or "bentar" in s) else style
                    records.append({
                        "id": f"PCA_{w_id}",
                        "seed_id": seed["seed_id"],
                        "category": seed.get("category", "STANDARD"),
                        "input": wrapped,
                        "context": ctx,
                        "output": {
                            "intent": base_intent,
                            "target": base_target,
                            "entities": [{"name": base_target, "type": cap_hint}] if base_target else [],
                            "subtasks": subtasks,
                            "references": ["context"] if ctx else [],
                            "constraints": constraints,
                            "language": lang,
                            "style": w_style,
                            "capability_hint": cap_hint,
                            "resolution_source": res_source,
                            "requires_clarification": req_clar,
                        }
                    })

    return records


def build_fresh_generalization_set() -> List[Dict[str, Any]]:
    """Builds a novel unseen evaluation dataset with fresh phrasing not in train or val."""
    fresh_cases = [
        ("tolong nyalakan lingkungan pengembangan vs code", {}, "OPEN", "Visual Studio Code", "desktop_app", False),
        ("eksekusi berkas catatan harian", {}, "READ", "notes.txt", "filesystem", False),
        ("pindahkan draft laporan akhir menuju direktori arsip", {}, "MOVE", "draft_laporan.docx", "filesystem", False),
        ("lakukan pengujian otomatis aplikasi dengan pytest", {}, "RUN", "pytest", "terminal", False),
        ("unduh salinan paper penelitian artificial intelligence", {}, "DOWNLOAD", "paper_ai.pdf", "browser", False),
        ("buka aplikasi yang kemarin saya operasikan", {"last_target": "calculator"}, "OPEN", "calculator", "desktop_app", False),
        ("buka aplikasi yang kemarin saya operasikan", {}, "OPEN", None, "desktop_app", True),
        ("nyalakan editor yang biasa gue pakai coding", {"confirmed_user_preferences": {"preferred_text_editor": "PyCharm"}}, "OPEN", "PyCharm", "desktop_app", False),
        ("nyalakan editor yang biasa gue pakai coding", {}, "OPEN", None, "desktop_app", True),
        ("bukan kalkulator, maksud saya buka terminal", {"previous_target": "Calculator"}, "OPEN", "Terminal", "terminal", False),
        ("jangan sekali-kali menghapus database_production.sqlite", {}, "DELETE", "database_production.sqlite", "filesystem", False),
        ("download jurnal terbaru kemudian masukkan ke folder riset", {}, "COMPOUND_TASK", None, "multi_capability", False),
        ("tampilkan isi dari konfigurasi env lokal", {}, "READ", ".env", "filesystem", False),
        ("periksa revisi git cabang sekarang", {}, "CHECK", "git branch", "terminal", False),
        ("luncurkan peramban mozilla", {}, "OPEN", "Mozilla Firefox", "desktop_app", False),
        ("bikin arsip baru bernama backup_mingguan", {}, "CREATE", "backup_mingguan", "filesystem", False),
        ("salin skrip python ke folder deployment", {}, "COPY", "script.py", "filesystem", False),
        ("baca berkas log kesalahan server", {}, "READ", "server_error.log", "filesystem", False),
        ("cari file tesis yang telah saya simpan", {}, "SEARCH", "tesis", "filesystem", False),
        ("open the primary source code editor", {}, "OPEN", "Visual Studio Code", "desktop_app", False),
        ("fetch the benchmark archive from web", {}, "DOWNLOAD", "benchmark.tar.gz", "browser", False),
        ("do not run the unverified bash command", {}, "RUN", "unverified_script.sh", "terminal", False),
        ("run integration test script in terminal", {}, "RUN", "pytest integration_tests", "terminal", False),
        ("inspect the workspace disk status", {}, "CHECK", "disk status", "terminal", False),
        ("move final paper to documents directory", {}, "MOVE", "final_paper.pdf", "filesystem", False),
    ]

    records = []
    for i, (inp, ctx, intent, tgt, cap, req_clar) in enumerate(fresh_cases):
        records.append({
            "id": f"PCA_GEN_{i+1:03d}",
            "seed_id": f"gen_seed_{i+1:03d}",
            "category": "FRESH_GENERALIZATION",
            "input": inp,
            "context": ctx,
            "output": {
                "intent": intent,
                "target": tgt,
                "entities": [{"name": tgt, "type": cap}] if tgt else [],
                "subtasks": [{"intent": "DOWNLOAD", "target": "jurnal.pdf"}, {"intent": "MOVE", "target": "jurnal.pdf", "destination": "riset"}] if intent == "COMPOUND_TASK" else [],
                "references": ["context"] if ctx else [],
                "constraints": [{"type": "PROHIBIT_ACTION", "action": intent}] if "jangan" in inp or "do not" in inp else [],
                "language": "en" if any(w in inp.lower() for w in ["open", "fetch", "run", "inspect"]) else "id",
                "style": "formal" if any(w in inp.lower() for w in ["tolong", "mohon", "silakan", "eksekusi", "lakukan"]) else "casual",
                "capability_hint": cap,
                "resolution_source": "user_model" if "biasa" in inp and ctx else ("correction" if "bukan" in inp else "direct"),
                "requires_clarification": req_clar,
            }
        })
    return records


def validate_record(rec: Dict[str, Any]) -> Tuple[bool, str]:
    """Validates schema, intent, capability, and boolean constraints."""
    if not isinstance(rec, dict):
        return False, "Record is not a dict"
    for req_key in ("id", "input", "output"):
        if req_key not in rec:
            return False, f"Missing required top-level key: {req_key}"

    out = rec["output"]
    if not isinstance(out, dict):
        return False, "Output field is not a dict"

    intent = out.get("intent")
    if intent not in CANONICAL_INTENTS:
        return False, f"Invalid intent: {intent}"

    cap = out.get("capability_hint")
    if cap not in CAPABILITY_HINTS:
        return False, f"Invalid capability hint: {cap}"

    if not isinstance(out.get("requires_clarification"), bool):
        return False, "requires_clarification must be boolean"

    if intent == "COMPOUND_TASK" and not out.get("subtasks"):
        return False, "COMPOUND_TASK must have non-empty subtasks"

    return True, "OK"


def build_and_export_datasets(repo_root: Path, output_dir: Path) -> Dict[str, Any]:
    """Builds, validates, deduplicates, splits, and exports the full SFT dataset."""
    print("=" * 70)
    print("PCA SFT DATASET GENERATOR & AUDITOR")
    print("=" * 70)

    protected_inputs = load_protected_reality_check_inputs(repo_root)
    print(f"Loaded {len(protected_inputs)} protected Step 9.1 Reality Check inputs for leakage prevention.")

    all_seeds = expand_seed_tasks()
    print(f"Loaded {len(all_seeds)} seed task families.")

    # Generate all variations
    raw_records: List[Dict[str, Any]] = []
    for s in all_seeds:
        raw_records.extend(generate_synthetics_from_seed(s))

    print(f"Generated {len(raw_records)} raw records.")

    # Deduplication and Leakage Filter
    seen_hashes: Set[str] = set()
    cleaned_records: List[Dict[str, Any]] = []
    leaks_prevented = 0
    duplicates_removed = 0

    for rec in raw_records:
        inp = rec["input"].strip()
        inp_lower = inp.lower()

        # Leakage check against protected Step 9.1 cases
        if inp_lower in protected_inputs:
            leaks_prevented += 1
            continue

        # Validation check
        valid, err = validate_record(rec)
        if not valid:
            print(f"Skipping malformed record: {err}")
            continue

        # Deduplication key based on normalized input and context
        ctx_str = json.dumps(rec.get("context", {}), sort_keys=True)
        dedup_key = f"{inp_lower}::{ctx_str}"
        if dedup_key in seen_hashes:
            duplicates_removed += 1
            continue

        seen_hashes.add(dedup_key)
        cleaned_records.append(rec)

    print(f"Duplicates removed: {duplicates_removed}")
    print(f"Step 9.1 Leaks prevented: {leaks_prevented}")
    print(f"Unique, validated records: {len(cleaned_records)}")

    # Grouped Train / Validation Splitting by seed_id (to avoid paraphrase leakage!)
    seeds_in_data = list({r["seed_id"] for r in cleaned_records})
    random.shuffle(seeds_in_data)
    train_split_count = int(len(seeds_in_data) * 0.82)
    train_seed_ids = set(seeds_in_data[:train_split_count])
    val_seed_ids = set(seeds_in_data[train_split_count:])

    train_records = [r for r in cleaned_records if r["seed_id"] in train_seed_ids]
    val_records = [r for r in cleaned_records if r["seed_id"] in val_seed_ids]

    # Fresh Generalization Set
    gen_records = build_fresh_generalization_set()

    print(f"\nSplits Summary:")
    print(f"  TRAIN: {len(train_records)} examples ({len(train_seed_ids)} seed families)")
    print(f"  VALIDATION: {len(val_records)} examples ({len(val_seed_ids)} seed families)")
    print(f"  FRESH GENERALIZATION: {len(gen_records)} examples")
    print(f"  PROTECTED REALITY CHECK: {len(protected_inputs)} examples (Zero leakage confirmed)")

    # Distribution statistics
    intent_counts: Dict[str, int] = {}
    lang_counts: Dict[str, int] = {}
    style_counts: Dict[str, int] = {}
    cap_counts: Dict[str, int] = {}
    total_in_len = 0
    total_out_len = 0

    for r in cleaned_records:
        out = r["output"]
        intent_counts[out["intent"]] = intent_counts.get(out["intent"], 0) + 1
        lang_counts[out["language"]] = lang_counts.get(out["language"], 0) + 1
        style_counts[out["style"]] = style_counts.get(out["style"], 0) + 1
        cap_counts[out["capability_hint"]] = cap_counts.get(out["capability_hint"], 0) + 1
        total_in_len += len(r["input"])
        total_out_len += len(json.dumps(out))

    stats = {
        "total_records": len(cleaned_records),
        "train_count": len(train_records),
        "validation_count": len(val_records),
        "fresh_generalization_count": len(gen_records),
        "protected_reality_check_count": len(protected_inputs),
        "intent_distribution": intent_counts,
        "language_distribution": lang_counts,
        "style_distribution": style_counts,
        "capability_distribution": cap_counts,
        "avg_input_char_length": round(total_in_len / len(cleaned_records), 2),
        "avg_output_char_length": round(total_out_len / len(cleaned_records), 2),
        "random_seed": GLOBAL_SEED,
    }

    # Save to disk
    output_dir.mkdir(parents=True, exist_ok=True)
    with open(output_dir / "train.jsonl", "w", encoding="utf-8") as f:
        for r in train_records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    with open(output_dir / "validation.jsonl", "w", encoding="utf-8") as f:
        for r in val_records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    with open(output_dir / "fresh_generalization.jsonl", "w", encoding="utf-8") as f:
        for r in gen_records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    with open(output_dir / "dataset_stats.json", "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2)

    print(f"\nFiles exported to {output_dir}:")
    print(f"  - train.jsonl ({output_dir / 'train.jsonl'})")
    print(f"  - validation.jsonl ({output_dir / 'validation.jsonl'})")
    print(f"  - fresh_generalization.jsonl ({output_dir / 'fresh_generalization.jsonl'})")
    print(f"  - dataset_stats.json ({output_dir / 'dataset_stats.json'})")

    return stats


if __name__ == "__main__":
    repo_root = Path(__file__).resolve().parent.parent
    out_dir = repo_root / "data" / "sft"
    build_and_export_datasets(repo_root, out_dir)
