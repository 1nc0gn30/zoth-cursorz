import base64
import http.server
import json
import pathlib
import py_compile
import shutil
import subprocess
import sys
import threading
import urllib.error
import urllib.request

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "training"))

from daemon import config as daemon_config
from daemon import cursor_manager as cm_mod
from daemon.cursor_manager import CursorManager, VirtualCursor
from daemon.input_engine import InputEngine
from adapters.claude_adapter import ClaudeComputerUseAdapter
from adapters.ui_tars_adapter import UITarsAdapter


def test_python_and_js_syntax():
    py_files = [
        REPO_ROOT / "bin" / "zoth-cursorz",
        REPO_ROOT / "bin" / "zoth-computer-use",
        *sorted((REPO_ROOT / "daemon").glob("*.py")),
        *sorted((REPO_ROOT / "adapters").glob("*.py")),
        *sorted((REPO_ROOT / "training").glob("*.py")),
    ]
    for py_file in py_files:
        py_compile.compile(str(py_file), doraise=True)

    node = shutil.which("node")
    if node:
        js_files = [
            REPO_ROOT / "overlay" / "cursor_renderer.js",
            REPO_ROOT / "overlay" / "main.js",
            REPO_ROOT / "launch_dashboard.js",
        ]
        for js_file in js_files:
            res = subprocess.run([node, "--check", str(js_file)], capture_output=True, text=True)
            assert res.returncode == 0, f"Syntax error in {js_file}: {res.stderr}"


@pytest.mark.parametrize("bin_name", ["zoth-cursorz", "zoth-computer-use"])
def test_cli_help_exits_zero(bin_name):
    cli_path = str(REPO_ROOT / "bin" / bin_name)
    res = subprocess.run([cli_path, "--help"], capture_output=True, text=True)
    assert res.returncode == 0
    assert f"Usage: {bin_name}" in res.stdout


def test_cli_presets_lists_cleanly():
    cli_path = str(REPO_ROOT / "bin" / "zoth-cursorz")
    res = subprocess.run([cli_path, "presets"], capture_output=True, text=True)
    assert res.returncode == 0
    assert "Presets" in res.stdout or "No presets" in res.stdout


def test_daemon_config_defaults():
    assert daemon_config.DAEMON_HOST == "127.0.0.1"
    assert daemon_config.DAEMON_PORT == 9990
    assert daemon_config.MAX_CURSORS == 16
    for agent_key in ("1nc0gn30", "zoth", "sentinel", "foundry", "default"):
        assert agent_key in daemon_config.DEFAULT_AGENT_STYLES
        style = daemon_config.DEFAULT_AGENT_STYLES[agent_key]
        assert style["color"].startswith("#")
        assert style["symbol"]


def test_virtual_cursor_and_manager_lifecycle(tmp_path, monkeypatch):
    shm_file = tmp_path / "zoth_cursorz.json"
    monkeypatch.setattr(cm_mod, "SHARED_MEM_PATH", str(shm_file))

    vc = VirtualCursor("1nc0gn30", x=100, y=200)
    assert vc.color == "#39d353"
    assert vc.symbol == "⣿"

    for i in range(15):
        vc.move_to(100 + i * 10, 200 + i * 5, action_text=f"step {i}")
    assert len(vc.trail) == 12
    assert vc.action_text == "step 14"

    vc.trigger_click("right")
    d = vc.to_dict()
    assert d["state"] == "clicking"
    assert d["click_type"] == "right"
    assert d["x"] == 240.0

    mgr = CursorManager()
    assert mgr.spawn("zoth", x=50, y=60) is not None
    assert mgr.get("zoth").name == "Zoth"
    assert shm_file.exists()
    persisted = json.loads(shm_file.read_text(encoding="utf-8"))
    assert persisted["count"] == 1

    # Auto-spawns unknown agent on update_position
    moved = mgr.update_position("auto_agent", 321, 654, action_text="Scanning")
    assert moved.x == 321.0 and moved.y == 654.0
    assert mgr.update_click("auto_agent", "double").click_type == "double"
    assert mgr.update_click("nonexistent") is None

    # MAX_CURSORS cap
    for i in range(daemon_config.MAX_CURSORS + 3):
        mgr.spawn(f"worker_{i}")
    assert len(mgr.cursors) == daemon_config.MAX_CURSORS

    assert mgr.remove("zoth") is True
    assert mgr.remove("zoth") is False


def test_input_engine_pure_routing_without_hardware(monkeypatch):
    monkeypatch.setattr(InputEngine, "_detect_android_devices", lambda self: None)
    eng = InputEngine(target_platform="android")
    assert eng.platform == "android"

    dispatched = []
    monkeypatch.setattr(eng, "_android_cmd", lambda args: dispatched.append(args) or True)

    assert eng.mouse_move(10, 20) is True
    assert eng.mouse_click(x=120, y=340) is True
    assert eng.mouse_click() is False
    assert eng.swipe(10, 20, 300, 400, 180) is True
    assert eng.type_text("hello world") is True
    assert eng.key_press("Return") is True
    assert eng.key_press("Escape") is True

    assert ["input", "tap", "120", "340"] in dispatched
    assert ["input", "swipe", "10", "20", "300", "400", "180"] in dispatched
    assert ["input", "text", "hello%sworld"] in dispatched
    assert ["input", "keyevent", "66"] in dispatched
    assert ["input", "keyevent", "111"] in dispatched


def test_daemon_http_api_isolated(tmp_path, monkeypatch):
    shm_file = tmp_path / "zoth_cursorz_http.json"
    monkeypatch.setattr(cm_mod, "SHARED_MEM_PATH", str(shm_file))
    monkeypatch.setattr(InputEngine, "_detect_android_devices", lambda self: None)

    from daemon import server as daemon_server

    isolated_mgr = CursorManager()
    isolated_mgr.spawn("zoth", x=960, y=540)
    monkeypatch.setattr(daemon_server, "cursor_mgr", isolated_mgr)

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), daemon_server.CursorAPIHandler)
    port = srv.server_port
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        base = f"http://127.0.0.1:{port}"
        with urllib.request.urlopen(f"{base}/api/health", timeout=5) as r:
            health = json.loads(r.read().decode())
            assert health["status"] == "online"
            assert health["service"] == "zoth-cursorz-daemon"
            assert health["cursors_active"] == 1

        req_spawn = urllib.request.Request(
            f"{base}/api/cursors/spawn",
            data=json.dumps({"agent_id": "tester", "x": 111, "y": 222}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_spawn, timeout=5) as r:
            assert r.status == 201
            assert json.loads(r.read().decode())["cursor"]["agent_id"] == "tester"

        req_move = urllib.request.Request(
            f"{base}/api/cursors/move",
            data=json.dumps({"agent_id": "tester", "x": 333, "y": 444, "execute_hardware": False}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_move, timeout=5) as r:
            moved = json.loads(r.read().decode())
            assert moved["cursor"]["x"] == 333.0 and moved["cursor"]["y"] == 444.0

        req_click = urllib.request.Request(
            f"{base}/api/cursors/click",
            data=json.dumps({"agent_id": "tester", "click_type": "left", "execute_hardware": False}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_click, timeout=5) as r:
            clicked = json.loads(r.read().decode())
            assert clicked["cursor"]["state"] == "clicking"

        req_del = urllib.request.Request(f"{base}/api/cursors/tester", method="DELETE")
        with urllib.request.urlopen(req_del, timeout=5) as r:
            assert json.loads(r.read().decode())["removed"] == "tester"

        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(f"{base}/api/cursors/tester", timeout=5)
        assert exc.value.code == 404
        exc.value.close()
    finally:
        srv.shutdown()
        srv.server_close()


def _raw_request(port, method, path, headers, body=None):
    import http.client
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    conn.putrequest(method, path, skip_host=True)
    for k, v in headers.items():
        conn.putheader(k, v)
    conn.endheaders(body)
    resp = conn.getresponse()
    out = (resp.status, dict(resp.getheaders()), resp.read())
    conn.close()
    return out


def test_daemon_http_guards_and_token_gate(tmp_path, monkeypatch):
    from daemon import server as daemon_server

    isolated_mgr = CursorManager()
    monkeypatch.setattr(daemon_server, "cursor_mgr", isolated_mgr)
    monkeypatch.setenv("ZOTH_CURSORZ_TOKEN", "")
    if "CURSORZ_API_TOKEN" in __import__("os").environ:
        monkeypatch.delenv("CURSORZ_API_TOKEN")

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), daemon_server.CursorAPIHandler)
    port = srv.server_port
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        # Host allowlist.
        code, _, _ = _raw_request(port, "GET", "/api/health", {"Host": "evil.example.com"})
        assert code == 403
        code, _, _ = _raw_request(port, "GET", "/api/cursors", {"Host": "169.254.169.254"})
        assert code == 403
        # CORS echo loopback-only + security headers + neutral banner.
        code, headers, _ = _raw_request(port, "GET", "/api/health",
                                        {"Host": "127.0.0.1", "Origin": "http://127.0.0.1:3000"})
        assert code == 200
        assert headers.get("Access-Control-Allow-Origin") == "http://127.0.0.1:3000"
        assert headers.get("Vary") == "Origin"
        assert headers.get("X-Content-Type-Options") == "nosniff"
        assert headers.get("Referrer-Policy") == "no-referrer"
        assert "Python" not in headers.get("Server", "")
        _, headers, _ = _raw_request(port, "GET", "/api/health",
                                     {"Host": "127.0.0.1", "Origin": "https://evil.example.com"})
        assert "Access-Control-Allow-Origin" not in headers
        # Malformed JSON is 400, never silent {}.
        code, _, body = _raw_request(port, "POST", "/api/cursors/spawn",
                                     {"Host": "127.0.0.1", "Content-Type": "application/json",
                                      "Content-Length": "7"}, body=b"{broken")
        assert code == 400
        assert b"malformed json" in body
        # Oversize body refused before reading.
        big = b'{"x": "' + b"y" * (2 * 1024 * 1024) + b'"}'
        code, _, body = _raw_request(port, "POST", "/api/cursors/spawn",
                                     {"Host": "127.0.0.1", "Content-Type": "application/json",
                                      "Content-Length": str(len(big))}, body=big)
        assert code == 413
        # Token gate activates when configured.
        monkeypatch.setenv("ZOTH_CURSORZ_TOKEN", "sekret-token")
        code, _, body = _raw_request(port, "POST", "/api/cursors/spawn",
                                     {"Host": "127.0.0.1", "Content-Type": "application/json",
                                      "Content-Length": "2"}, body=b"{}")
        assert code == 401
        ok_body = json.dumps({"agent_id": "authed"}).encode()
        code, _, body = _raw_request(port, "POST", "/api/cursors/spawn",
                                     {"Host": "127.0.0.1", "Content-Type": "application/json",
                                      "Content-Length": str(len(ok_body)),
                                      "Authorization": "Bearer sekret-token"}, body=ok_body)
        assert code == 201, body
        # GET stays open (read-only telemetry).
        code, _, _ = _raw_request(port, "GET", "/api/cursors", {"Host": "127.0.0.1"})
        assert code == 200
    finally:
        srv.shutdown()
        srv.server_close()


def test_vlm_adapters_offline_helpers(tmp_path):
    dummy_img = tmp_path / "frame.png"
    dummy_img.write_bytes(b"\x89PNG\r\n\x1a\nfake")

    claude = ClaudeComputerUseAdapter(api_key="")
    assert claude.format_screenshot(str(dummy_img)) == base64.b64encode(b"\x89PNG\r\n\x1a\nfake").decode()
    fallback = claude.execute_step("Click OK", str(dummy_img))
    assert fallback["action"] == "click"
    assert fallback["x"] == 960 and fallback["y"] == 540

    uitars = UITarsAdapter()
    assert uitars.encode_image(str(dummy_img)) == base64.b64encode(b"\x89PNG\r\n\x1a\nfake").decode()
    err = uitars.predict_action(str(tmp_path / "missing.png"), "Click OK")
    assert "error" in err


def test_vision_analyzer_and_action_recorder_synthetic(tmp_path):
    cv2 = pytest.importorskip("cv2")
    np = pytest.importorskip("numpy")
    from vision_analyzer import VisionAnalyzer
    from action_recorder import ActionRecorder

    # Create deterministic synthetic image with a distinct landmark pattern
    img = np.zeros((240, 320, 3), dtype=np.uint8)
    cv2.rectangle(img, (120, 80), (200, 160), (40, 180, 240), -1)
    cv2.circle(img, (160, 120), 22, (255, 255, 255), 3)
    screen_path = tmp_path / "screen.png"
    crop_path = tmp_path / "crop.png"
    cv2.imwrite(str(screen_path), img)

    va = VisionAnalyzer(crop_radius=32)
    landmark = va.extract_landmark_crop(str(screen_path), 160, 120, save_crop_path=str(crop_path))
    assert landmark is not None
    assert crop_path.exists()
    assert landmark["box"] == [128, 88, 192, 152]

    match = va.verify_landmark_match(str(screen_path), str(crop_path), 160, 120)
    assert match["match"] is True
    assert match["score"] >= 0.95
    assert match["drift_px"] <= 1.0

    missing = va.verify_landmark_match(str(tmp_path / "nope.png"), str(crop_path), 160, 120)
    assert missing["match"] is False

    rec = ActionRecorder(preset_name="unit_preset", presets_dir=str(tmp_path), platform="linux")
    session = rec.begin_session()
    assert session["status"] == "recording"
    rec.record_swipe(10, 20, 100, 120, duration_ms=150)
    rec.record_type("hello")
    rec.record_key("Return")
    out_json = rec.finalize_preset(description="Unit test workflow")
    saved = json.loads(pathlib.Path(out_json).read_text(encoding="utf-8"))
    assert saved["preset_name"] == "unit_preset"
    assert saved["total_steps"] == 3
    assert [s["type"] for s in saved["steps"]] == ["swipe", "type", "key"]
