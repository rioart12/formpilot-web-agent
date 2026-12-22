"""
Smoke Test for Packaged Personal Cognitive Agent (PCA.exe).

Directly launches the compiled binary:
  dist/PCA/PCA.exe
Verifies:
1. Executable startup & process lifecycle
2. Health check endpoint (GET /api/agent/health -> 200 OK)
3. Demo UI serving (GET /demo -> 200 OK HTML)
4. Real task submission (POST /api/agent/task)
5. Sandbox filesystem execution and artifact verification
6. Clean termination and resource cleanup
"""

import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.request
import urllib.error

PROJECT_ROOT = Path(__file__).resolve().parent.parent
EXE_PATH = PROJECT_ROOT / "dist" / "PCA" / "PCA.exe"
TEST_PORT = 8015
BASE_URL = f"http://127.0.0.1:{TEST_PORT}"


def run_smoke_test():
    print("=" * 60)
    print("PCA STANDALONE EXECUTABLE SMOKE TEST")
    print(f"Target Binary: {EXE_PATH}")
    print(f"Test Endpoint: {BASE_URL}")
    print("=" * 60)

    if not EXE_PATH.exists():
        print(f"FAIL: Executable does not exist at {EXE_PATH}")
        sys.exit(1)

    print(f"[1/6] Binary verified ({EXE_PATH.stat().st_size / (1024*1024):.2f} MB)")

    # 1. Launch Executable Process
    print(f"[2/6] Launching PCA.exe on port {TEST_PORT} with --no-browser...")
    cmd = [
        str(EXE_PATH),
        "--host", "127.0.0.1",
        "--port", str(TEST_PORT),
        "--no-browser",
    ]

    start_launch = time.perf_counter()
    proc = subprocess.Popen(
        cmd,
        cwd=str(EXE_PATH.parent),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    try:
        # 2. Poll Health Endpoint
        print("[3/6] Polling health check endpoint (GET /api/agent/health)...")
        health_data = None
        health_url = f"{BASE_URL}/api/agent/health"
        max_wait = 25.0
        poll_start = time.perf_counter()

        while time.perf_counter() - poll_start < max_wait:
            if proc.poll() is not None:
                stdout, stderr = proc.communicate()
                print(f"FAIL: Process exited prematurely with code {proc.returncode}")
                print(f"STDOUT:\n{stdout}")
                print(f"STDERR:\n{stderr}")
                sys.exit(1)
            try:
                with urllib.request.urlopen(health_url, timeout=1.0) as resp:
                    if resp.status == 200:
                        health_data = json.loads(resp.read().decode("utf-8"))
                        startup_latency = (time.perf_counter() - start_launch) * 1000
                        print(f"      Health check PASSED in {startup_latency:.1f} ms!")
                        break
            except Exception:
                time.sleep(0.3)

        if not health_data:
            print("FAIL: Health check timed out after 25 seconds.")
            sys.exit(1)

        print(f"      Status:               {health_data.get('status')}")
        print(f"      App Name:             {health_data.get('app', {}).get('name')}")
        print(f"      Language Mode:        {health_data.get('language_engine', {}).get('mode')}")
        print(f"      LLM Loaded:           {health_data.get('language_engine', {}).get('llm_loaded')}")
        print(f"      Fallback Active:      {health_data.get('language_engine', {}).get('fallback_active')}")
        print(f"      Sandboxes Enforced:   {health_data.get('security', {}).get('sandbox_enforced')}")
        print(f"      LLM Gateway Mode:     {health_data.get('llm_gateway', {}).get('mode')}")
        print(f"      Browser Profiles:     {health_data.get('capabilities', {}).get('browser', {}).get('profiles_count')}")
        print(f"      Authorized Roots:     {health_data.get('capabilities', {}).get('filesystem', {}).get('authorized_roots_count')}")
        voice_diag = health_data.get('voice', {})
        print(f"      Voice Enabled:        {voice_diag.get('enabled')}")
        print(f"      Voice STT Avail:      {voice_diag.get('stt_available')}")
        print(f"      Voice TTS Avail:      {voice_diag.get('tts_available')}")

        # Test Voice Status Endpoint
        voice_url = f"{BASE_URL}/api/voice/status"
        with urllib.request.urlopen(voice_url, timeout=2.0) as resp:
            voice_status = json.loads(resp.read().decode("utf-8"))
            assert resp.status == 200
            print(f"      Voice Status PASSED (state={voice_status.get('state')})")

        # Test Browser Profiles Endpoint
        profiles_url = f"{BASE_URL}/api/browser/profiles"
        with urllib.request.urlopen(profiles_url, timeout=2.0) as resp:
            profiles_data = json.loads(resp.read().decode("utf-8"))
            assert resp.status == 200
            print(f"      Browser Profiles PASSED (count={len(profiles_data.get('profiles', []))})")

        # Test Filesystem Roots Endpoint
        roots_url = f"{BASE_URL}/api/filesystem/roots"
        with urllib.request.urlopen(roots_url, timeout=2.0) as resp:
            roots_data = json.loads(resp.read().decode("utf-8"))
            assert resp.status == 200
            print(f"      Filesystem Roots PASSED (roots={len(roots_data.get('authorized_roots', []))})")

        # 3. Test Demo UI Serving
        print("[4/6] Verifying Demo UI serving (GET /demo)...")
        demo_url = f"{BASE_URL}/demo"
        with urllib.request.urlopen(demo_url, timeout=2.0) as resp:
            demo_html = resp.read().decode("utf-8")
            assert resp.status == 200
            assert "Personal Cognitive Agent" in demo_html
            assert "html" in resp.headers.get("content-type", "").lower()
            print(f"      Demo UI PASSED ({len(demo_html)} bytes HTML served)")

        # 4. Submit Real Deterministic Task
        print("[5/6] Submitting real task to PersonalBrain...")
        task_url = f"{BASE_URL}/api/agent/task"
        payload = json.dumps({
            "input": "buat folder demo_hackathon_step14",
            "context": {}
        }).encode("utf-8")
        req = urllib.request.Request(
            task_url,
            data=payload,
            headers={"Content-Type": "application/json"}
        )

        with urllib.request.urlopen(req, timeout=15.0) as resp:
            submit_data = json.loads(resp.read().decode("utf-8"))
            task_id = submit_data["task_id"]
            print(f"      Task submitted: ID = {task_id}")

        # Poll Task Completion
        task_poll_url = f"{BASE_URL}/api/agent/task/{task_id}"
        task_final = None
        task_start = time.perf_counter()
        while time.perf_counter() - task_start < 10.0:
            with urllib.request.urlopen(task_poll_url, timeout=2.0) as resp:
                task_final = json.loads(resp.read().decode("utf-8"))
                if task_final.get("status") in ("COMPLETED", "FAILED"):
                    break
            time.sleep(0.2)

        print(f"      Task Status:          {task_final.get('status')}")
        print(f"      Subgoals:             {task_final.get('subgoals')}")
        print(f"      Verification:         {task_final.get('verification')}")
        assert task_final.get("status") == "COMPLETED", f"Expected COMPLETED, got {task_final.get('status')}"
        verification = task_final.get("verification") or {}
        print(f"      Task Verified:        {verification.get('verified')}")

        # Verify Created Directory on Disk inside Sandbox
        sandbox_dir = EXE_PATH.parent / "workspace" / "sandbox"
        created_dir = sandbox_dir / "demo_hackathon_step14"
        print(f"      Verifying Sandbox Directory: {created_dir}")
        assert created_dir.exists(), f"Expected directory not found: {created_dir}"
        assert created_dir.is_dir(), f"Expected directory, but was not dir: {created_dir}"
        print(f"      Directory Verified:   {created_dir} (EXISTS)")

        # 5. Clean Shutdown
        print("[6/6] Testing clean shutdown of PCA.exe...")
        proc.terminate()
        try:
            stdout, stderr = proc.communicate(timeout=6.0)
            print(f"      Process exited cleanly with code: {proc.returncode}")
        except subprocess.TimeoutExpired:
            print("      Warning: Process did not terminate within 6s, killing...")
            proc.kill()
            stdout, stderr = proc.communicate()

        print("=" * 60)
        print("ALL PACKAGED EXECUTABLE SMOKE TESTS PASSED!")
        print("=" * 60)

    except Exception as exc:
        print(f"\nEXCEPTION DURING SMOKE TEST: {exc}")
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=3.0)
        raise


if __name__ == "__main__":
    run_smoke_test()
