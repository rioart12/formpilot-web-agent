# PCA Windows Packaging & Deployment Guide

This directory contains the packaging scripts, configuration, and instructions for building and running the standalone Windows package of the **Personal Cognitive Agent (PCA)**.

---

## 1. Overview & Architecture

The Windows package bundles the hardened PCA runtime into an optimized `--onedir` distribution (`dist/PCA/`):

- **Single Entrypoint:** `dist\PCA\PCA.exe` (built from `run_pca.py`).
- **Core Runtime:** FastAPI REST API, WebSocket event streaming, PersonalBrain orchestration, and Deterministic Fast-Path / Language Interpreter.
- **Embedded Web UI:** Local Demo interface (`agent/runtime/static/demo.html`) accessible at `http://127.0.0.1:8000/demo`.
- **Dynamic Path Resolution:** Paths resolve dynamically relative to executable location or `PCA_HOME` environment variable; zero machine-specific hardcoded paths.
- **LLM Optionality:** Default distribution operates without heavy 8GB model weights via graceful deterministic fallback.

---

## 2. Build Commands

### Prerequisites
- Windows 10/11 (64-bit)
- Python 3.10+
- PyInstaller (`pip install pyinstaller`)

### Build with PowerShell Script
To build the distribution reproducibly:
```powershell
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
```

For a clean rebuild (removes previous `build/` and `dist/` folders first):
```powershell
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1 -Clean
```

### Direct PyInstaller Command
```powershell
python -m PyInstaller --clean pca.spec
```

---

## 3. Run Commands

### One-Click Launch (Default Target UX)
Double-click `dist\PCA\PCA.exe` or execute from PowerShell:
```powershell
.\dist\PCA\PCA.exe
```

**What Happens:**
1. PCA backend starts and loads configuration.
2. PersonalBrain and capability registry initialize.
3. FastAPI HTTP server binds to `127.0.0.1:8000`.
4. Background health monitor polls `http://127.0.0.1:8000/api/agent/health` until ready.
5. Default web browser automatically opens to `http://127.0.0.1:8000/demo`.
6. Runtime remains active and responsive.

### Custom Host, Port, or Language Mode
```powershell
.\dist\PCA\PCA.exe --host 127.0.0.1 --port 8080 --mode deterministic
```

### Headless / Automated Testing Run (No Browser Auto-Launch)
```powershell
.\dist\PCA\PCA.exe --no-browser
```

### Custom Configuration File
```powershell
.\dist\PCA\PCA.exe --config .\dist\PCA\config\default_config.json
```

---

## 4. Clean Commands

To clean packaging artifacts and reset build folders:
```powershell
# PowerShell
Remove-Item -Recurse -Force build, dist
```
Or using the build script switch:
```powershell
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1 -Clean
```

---

## 5. Troubleshooting

### Port Conflict (Address already in use)
If port 8000 is occupied by another application:
```powershell
.\dist\PCA\PCA.exe --port 8005
```

### Headless / CI Execution
If running on a headless runner or automated test environment without a display:
```powershell
.\dist\PCA\PCA.exe --no-browser
```

### Verifying Runtime Health Manually
Query the health check endpoint using `curl` or PowerShell:
```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/agent/health"
```
Expected response:
```json
{
  "status": "healthy",
  "llm_loaded": false,
  "language_mode": "hybrid",
  "deterministic_fallback_active": true
}
```

### LLM Adapter Integration (Optional)
If local QLoRA adapter weights are available, place them in:
```
dist\PCA\models\pca_semantic_model\adapter\
```
Or set the environment variable:
```powershell
$env:PCA_LLM_ADAPTER_PATH = "C:\path\to\adapter"
```
If absent, PCA automatically and safely operates in deterministic mode without crashes.

---

## 6. Clean Shutdown

- In the console window: Press `Ctrl+C`.
- The runtime will catch the interrupt, cleanly unload resources, close any active browser contexts, and terminate all child processes with exit code 0.
