"""
Step 9 Test Suite: Personal Language Understanding.

Comprehensive verification of:
1. Formal English input understanding
2. Formal Indonesian input understanding
3. Casual Indonesian input understanding
4. Indonesian slang and conversational particle handling
5. Common abbreviations normalization
6. Typo tolerance: github
7. Typo tolerance: vscode
8. Typo tolerance: browser
9. Typo tolerance: research
10. Code-switching: Indonesian-English compound browser/search
11. Code-switching: Indonesian-English compound folder/read
12. Canonical intent extraction: OPEN
13. Canonical intent extraction: SEARCH
14. Canonical intent extraction: FIND
15. Canonical intent extraction: DOWNLOAD
16. Canonical intent extraction: RUN
17. Contextual reference resolution: 'yang tadi' via recent session context
18. Contextual reference resolution: 'yang kemarin' via Experience Engine
19. Habitual reference resolution: 'yang biasa' with confirmed user preference
20. Habitual reference resolution: 'yang biasa' without preference triggers ambiguity/clarification
21. User-specific vocabulary learning as CANDIDATE item in User Model
22. User-specific vocabulary elevation upon CONFIRMED status
23. Ambiguity detection on polysemous or unresolvable natural language
24. Entity resolution: application name mapping ('kalkulator' -> 'calc' / 'Calculator')
25. Entity resolution: filesystem path mapping ('folder download' -> standard path)
26. Natural language routing to Browser capability
27. Natural language routing to Filesystem capability
28. Natural language routing to Terminal capability
29. Natural language routing to DesktopApp capability
30. Security: Destructive actions in natural language ('hapus folder backup') enforce confirmation gate
"""

import os
import sys
from pathlib import Path
from unittest.mock import MagicMock
import pytest

from agent.brain.adaptive_controller import AdaptiveController, NextAction
from agent.brain.event_bus import EventBus
from agent.brain.models import (
    AgentTask,
    BrainEventType,
    CapabilityStatus,
    TaskStatus,
)
from agent.brain.personal_brain import PersonalBrain
from agent.capabilities.application_resolver import (
    ApplicationResolver,
    DiscoveredApplication,
)
from agent.capabilities.desktop_app_capability import DesktopAppCapability
from agent.capabilities.filesystem_capability import FilesystemCapability
from agent.capabilities.terminal_capability import TerminalCapability
from agent.experience.models import ExperienceRecord, ExperienceScope, ExperienceStatus
from agent.experience.service import ExperienceService
from agent.experience.store import ExperienceStore
from agent.language.interpreter import LanguageInterpreter
from agent.language.models import (
    CanonicalEntity,
    CanonicalIntent,
    CanonicalTask,
    LanguageStyle,
    ResolutionSource,
)
from agent.language.normalizer import TextNormalizer
from agent.language.resolver import ContextEntityResolver
from agent.permissions.service import PermissionService
from agent.permissions.store import PermissionStore
from agent.user_model.models import (
    KnowledgeCategory,
    KnowledgeItem,
    KnowledgeScope,
    KnowledgeStatus,
)
from agent.user_model.service import UserModelService
from agent.user_model.store import UserModelStore


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def normalizer():
    return TextNormalizer()


@pytest.fixture
def interpreter(normalizer):
    return LanguageInterpreter(normalizer=normalizer)


@pytest.fixture
def temp_user_model(tmp_path):
    store = UserModelStore(storage_path=tmp_path / "user_model_test.json")
    return UserModelService(store=store)


@pytest.fixture
def temp_experience_service(tmp_path):
    store = ExperienceStore(storage_path=tmp_path / "experience_test.json")
    return ExperienceService(store=store)


@pytest.fixture
def mock_app_resolver():
    apps = [
        DiscoveredApplication(
            name="Calculator",
            executable_path=r"C:\Windows\System32\calc.exe",
            aliases=["calc", "calculator", "kalkulator"],
            source="test",
        ),
        DiscoveredApplication(
            name="Visual Studio Code",
            executable_path=r"C:\Program Files\Microsoft VS Code\Code.exe",
            aliases=["code", "vscode", "vsc", "editor", "text editor"],
            source="test",
        ),
        DiscoveredApplication(
            name="Notepad",
            executable_path=r"C:\Windows\System32\notepad.exe",
            aliases=["notepad", "editor", "text editor"],
            source="test",
        ),
        DiscoveredApplication(
            name="Google Chrome",
            executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            aliases=["chrome", "browser", "google chrome"],
            source="test",
        ),
    ]
    return ApplicationResolver(preloaded_apps=apps)


@pytest.fixture
def entity_resolver():
    return ContextEntityResolver()


@pytest.fixture
def brain(tmp_path, temp_user_model, temp_experience_service, mock_app_resolver):
    perm_store = PermissionStore(storage_path=tmp_path / "perm_test.json")
    perms = PermissionService(store=perm_store)
    perms.grant("desktop_app")

    def mock_launcher(exe, args):
        proc = MagicMock()
        proc.pid = 9999
        return proc

    desktop_cap = DesktopAppCapability(
        resolver=mock_app_resolver,
        permission_service=perms,
        process_launcher=mock_launcher,
    )
    fs_cap = FilesystemCapability(allowed_roots=[tmp_path])
    term_cap = TerminalCapability(allowed_working_roots=[tmp_path])

    pb = PersonalBrain(
        user_model=temp_user_model,
        experience_service=temp_experience_service,
        permissions=perms,
    )
    pb.registry.register(desktop_cap)
    pb.registry.register(fs_cap)
    pb.registry.register(term_cap)
    return pb


# ---------------------------------------------------------------------------
# Test Cases 1 - 11: Language Normalization & Semantic Parsing
# ---------------------------------------------------------------------------

def test_01_formal_english(interpreter):
    task = interpreter.interpret("Please open the browser and navigate to github.com")
    assert task.intent == CanonicalIntent.OPEN
    assert task.language == "en"
    assert task.style == "formal"
    assert task.confidence >= 0.8
    assert any(e.entity_type in ("website", "application") for e in task.entities)


def test_02_formal_indonesian(interpreter):
    task = interpreter.interpret("Tolong buka peramban dan cari informasi terbaru")
    assert task.intent == CanonicalIntent.OPEN
    assert task.language == "id"
    assert task.style in ("formal", "casual")
    assert task.confidence >= 0.8


def test_03_casual_indonesian(interpreter):
    task = interpreter.interpret("bukain vscode dong")
    assert task.intent == CanonicalIntent.OPEN
    assert task.target.lower() == "vscode"
    assert task.language == "id"
    assert task.style in ("casual", "formal", "slang")


def test_04_indonesian_slang(interpreter):
    task = interpreter.interpret("gas buka terminal")
    assert task.intent == CanonicalIntent.OPEN
    assert task.target.lower() == "terminal"
    assert task.style == "slang"
    assert task.confidence >= 0.8


def test_05_common_abbreviations(normalizer):
    norm = normalizer.normalize("buka folder yg kmrn gw bikin")
    assert "yang" in norm
    assert "kemaren" in norm
    assert "saya" in norm or "gue" in norm
    assert "buat" in norm


def test_06_typo_tolerance_github(normalizer):
    norm = normalizer.normalize("buka githb dong")
    assert "github" in norm


def test_07_typo_tolerance_vscode(normalizer):
    norm = normalizer.normalize("tolong jalanin vscdoe")
    assert "vscode" in norm


def test_08_typo_tolerance_browser(normalizer):
    norm = normalizer.normalize("buka broswer sekarang")
    assert "browser" in norm


def test_09_typo_tolerance_research(normalizer):
    norm = normalizer.normalize("masuk ke folder reasearch")
    assert "research" in norm


def test_10_code_switching_browser_search(interpreter):
    task = interpreter.interpret("open browser terus search paper AI")
    assert task.intent == CanonicalIntent.OPEN
    assert "browser" in (task.target or "").lower()
    assert len(task.sub_tasks) == 1
    assert task.sub_tasks[0]["intent"] == "SEARCH"
    assert "paper ai" in task.sub_tasks[0]["target"].lower()
    assert task.language in ("mixed", "id", "en")


def test_11_code_switching_folder_read(interpreter):
    task = interpreter.interpret("buka folder research terus read file summary.txt")
    assert task.intent == CanonicalIntent.OPEN
    assert "folder research" in (task.target or "").lower()
    assert len(task.sub_tasks) == 1
    assert task.sub_tasks[0]["intent"] == "READ"
    assert "summary.txt" in task.sub_tasks[0]["target"].lower()


# ---------------------------------------------------------------------------
# Test Cases 12 - 16: Intent Extraction
# ---------------------------------------------------------------------------

def test_12_intent_extraction_open(interpreter):
    t1 = interpreter.interpret("launch application notepad")
    t2 = interpreter.interpret("bukain calc")
    assert t1.intent == CanonicalIntent.OPEN
    assert t2.intent == CanonicalIntent.OPEN


def test_13_intent_extraction_search(interpreter):
    task = interpreter.interpret("cari paper machine learning di internet")
    assert task.intent == CanonicalIntent.SEARCH
    assert "paper machine learning" in (task.target or "").lower()


def test_14_intent_extraction_find(interpreter):
    task = interpreter.interpret("temukan file test.py")
    assert task.intent == CanonicalIntent.FIND
    assert "test.py" in (task.target or "").lower()


def test_15_intent_extraction_download(interpreter):
    t1 = interpreter.interpret("download dataset.zip")
    t2 = interpreter.interpret("unduh berkas laporan.pdf")
    assert t1.intent == CanonicalIntent.DOWNLOAD
    assert t2.intent == CanonicalIntent.DOWNLOAD


def test_16_intent_extraction_run(interpreter):
    t1 = interpreter.interpret("jalankan pytest")
    t2 = interpreter.interpret("run python test.py")
    assert t1.intent == CanonicalIntent.RUN
    assert t2.intent == CanonicalIntent.RUN


# ---------------------------------------------------------------------------
# Test Cases 17 - 20: Contextual & Habitual Reference Resolution
# ---------------------------------------------------------------------------

def test_17_contextual_resolution_yang_tadi(interpreter, entity_resolver):
    raw_task = interpreter.interpret("buka yang tadi")
    assert raw_task.references.get("temporal") == "previous_interaction"

    context = {"last_opened_target": "project_report.docx"}
    resolved = entity_resolver.resolve(raw_task, context=context)
    assert resolved.target == "project_report.docx"
    assert resolved.resolution_source == ResolutionSource.CONTEXTUAL.value
    assert not resolved.ambiguity


def test_18_contextual_resolution_yang_kemarin(interpreter, entity_resolver, temp_experience_service):
    # Add a completed prior experience record
    exp = ExperienceRecord(
        task_signature="open_analysis_script",
        task_description="analysis_script.py",
        status=ExperienceStatus.VALIDATED,
        lessons=["File located at workspace root"],
    )
    temp_experience_service.store.save(exp)

    raw_task = interpreter.interpret("buka yang kemarin")
    assert raw_task.references.get("temporal") == "previous_session"

    resolved = entity_resolver.resolve(raw_task, experience_service=temp_experience_service)
    assert resolved.target == "analysis_script.py"
    assert resolved.resolution_source == ResolutionSource.EXPERIENCE.value
    assert not resolved.ambiguity


def test_19_habitual_resolution_yang_biasa_with_preference(interpreter, entity_resolver, temp_user_model):
    # Confirmed preference for text editor
    temp_user_model.add_confirmed(
        key="preferred_text_editor",
        value="Visual Studio Code",
        category=KnowledgeCategory.PREFERENCE,
    )

    raw_task = interpreter.interpret("buka yang biasa buat coding")
    assert raw_task.references.get("habitual") is True
    assert raw_task.references.get("domain") == "coding"

    resolved = entity_resolver.resolve(raw_task, user_model=temp_user_model)
    assert resolved.target == "Visual Studio Code"
    assert resolved.resolution_source == ResolutionSource.USER_MODEL.value
    assert not resolved.ambiguity


def test_20_habitual_resolution_yang_biasa_without_preference(interpreter, entity_resolver, temp_user_model):
    # No confirmed preference
    raw_task = interpreter.interpret("buka yang biasa buat coding")
    resolved = entity_resolver.resolve(raw_task, user_model=temp_user_model)
    assert resolved.ambiguity is True
    assert len(resolved.ambiguity_candidates) > 0


# ---------------------------------------------------------------------------
# Test Cases 21 - 23: User-Specific Vocabulary Learning & Ambiguity
# ---------------------------------------------------------------------------

def test_21_user_specific_vocabulary_learned_candidate(entity_resolver, temp_user_model):
    item = entity_resolver.record_user_vocabulary_candidate(
        phrase="skripsi",
        meaning="C:/thesis/final.docx",
        user_model=temp_user_model,
        confidence=0.7,
    )
    assert item.status == KnowledgeStatus.CANDIDATE
    assert item.key == "phrase:skripsi"
    assert item.value == "C:/thesis/final.docx"

    # Verifies candidate is stored but not confirmed yet
    retrieved = temp_user_model.store.get(item.id)
    assert retrieved is not None
    assert retrieved.status == KnowledgeStatus.CANDIDATE


def test_22_user_specific_vocabulary_confirmed_boosts_confidence(interpreter, entity_resolver, temp_user_model):
    # 1. Record candidate vocabulary
    item = entity_resolver.record_user_vocabulary_candidate(
        phrase="skripsi",
        meaning="C:/thesis/final.docx",
        user_model=temp_user_model,
    )
    raw_task = interpreter.interpret("buka skripsi")

    # Before confirmation, does not resolve to the custom meaning
    unresolved = entity_resolver.resolve(raw_task, user_model=temp_user_model)
    assert unresolved.target != "C:/thesis/final.docx"

    # 2. Confirm vocabulary item
    temp_user_model.confirm_candidate(item.id)

    # After confirmation, resolves with elevated confidence
    resolved = entity_resolver.resolve(raw_task, user_model=temp_user_model)
    assert resolved.target == "C:/thesis/final.docx"
    assert resolved.resolution_source == ResolutionSource.USER_MODEL.value
    assert resolved.confidence == 1.0


def test_23_ambiguity_detection_unresolved_reference(interpreter, entity_resolver):
    raw_task = interpreter.interpret("buka yang tadi")
    # No context provided -> Ambiguity flagged
    resolved = entity_resolver.resolve(raw_task, context={})
    assert resolved.ambiguity is True
    assert resolved.confidence <= 0.5


# ---------------------------------------------------------------------------
# Test Cases 24 - 25: Entity Resolution
# ---------------------------------------------------------------------------

def test_24_entity_resolution_application_name_mapping(interpreter, entity_resolver, mock_app_resolver):
    raw_task = interpreter.interpret("bukain kalkulator dong")
    resolved = entity_resolver.resolve(raw_task, app_resolver=mock_app_resolver)
    assert resolved.target == "Calculator"
    assert any(e.entity_type == "application" and e.name == "Calculator" for e in resolved.entities)


def test_25_entity_resolution_filesystem_path_mapping(interpreter, entity_resolver):
    context = {"download_dir": r"C:\Users\CustomUser\Downloads"}
    raw_task = interpreter.interpret("buka folder download")
    resolved = entity_resolver.resolve(raw_task, context=context)

    folder_entities = [e for e in resolved.entities if e.entity_type == "folder"]
    assert len(folder_entities) > 0
    assert folder_entities[0].resolved_value == r"C:\Users\CustomUser\Downloads"


# ---------------------------------------------------------------------------
# Test Cases 26 - 29: Dynamic Brain Capability Routing
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_26_routing_indonesian_query_to_browser(brain):
    task = AgentTask(user_input="Tolong cari informasi paper AI terbaru")
    await brain._stage_understand(task, task.context)
    cap = await brain._stage_select_capability(task)
    assert cap is not None
    assert cap.name == "browser"
    assert task.selected_capability == "browser"


@pytest.mark.asyncio
async def test_27_routing_indonesian_query_to_filesystem(brain):
    task = AgentTask(user_input="Tolong carikan file skripsi di folder dokumen")
    await brain._stage_understand(task, task.context)
    cap = await brain._stage_select_capability(task)
    assert cap is not None
    assert cap.name == "filesystem"
    assert task.selected_capability == "filesystem"


@pytest.mark.asyncio
async def test_28_routing_indonesian_query_to_terminal(brain):
    task = AgentTask(user_input="gas jalanin pytest di terminal")
    await brain._stage_understand(task, task.context)
    cap = await brain._stage_select_capability(task)
    assert cap is not None
    assert cap.name == "terminal"
    assert task.selected_capability == "terminal"


@pytest.mark.asyncio
async def test_29_routing_indonesian_query_to_desktop_app(brain):
    task = AgentTask(user_input="bukain vscode dong")
    await brain._stage_understand(task, task.context)
    cap = await brain._stage_select_capability(task)
    assert cap is not None
    assert cap.name == "desktop_app"
    assert task.selected_capability == "desktop_app"


# ---------------------------------------------------------------------------
# Test Case 30: Natural Language Security & Destructive Confirmation Gate
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_30_security_destructive_natural_language_requires_confirmation(brain):
    """Destructive natural language commands ('hapus folder backup') must never bypass confirmation gate."""
    task = AgentTask(user_input="hapus folder backup")
    brain._tasks[task.task_id] = task

    events = []
    async def on_event(e):
        events.append(e)
    brain.event_bus.subscribe(task.task_id, on_event)

    # Run loop synchronously
    await brain._run_loop(task, task.context)

    # Must be stopped in AWAITING_USER status with confirmation request
    assert task.status == TaskStatus.AWAITING_USER
    assert task.confirmation_request is not None
    assert task.context.get("risk_level") == "IRREVERSIBLE"

    confirm_events = [e for e in events if e.type == BrainEventType.USER_CONFIRMATION_REQUIRED]
    assert len(confirm_events) == 1
    assert confirm_events[0].data.get("risk") == "IRREVERSIBLE"
    assert "confirmation required" in confirm_events[0].data.get("message", "").lower()

    # Denying confirmation must cancel task honestly
    await brain.confirm_task(task.task_id, confirmed=False)
    assert task.status == TaskStatus.FAILED
    assert "cancelled by user" in task.error.lower()
