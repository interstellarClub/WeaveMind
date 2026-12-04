from __future__ import annotations

import json
import shutil
import threading
import urllib.request
from base64 import b64encode
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from pineacam_demo.graph_db import GraphStore
from pineacam_demo.local_ai import prepare_local
from pineacam_demo.model_client import ExternalModel
from pineacam_demo.server import DemoApplication, DemoHandler
from pineacam_demo.sync import create_encrypted_snapshot, verify_encrypted_snapshot


def test_graph_import_auto_relations_and_manual_edits(tmp_path: Path) -> None:
    store = GraphStore(tmp_path / "device")
    store.initialize()
    try:
        text = "知识管理需要主动发现观点冲突，而不是只做分类和检索。"
        prepared = prepare_local(text)
        result = store.ingest(
            text=text,
            input_mode="touch",
            privacy_level="L2",
            prepared=prepared,
            object_refs=[],
            model_id="local-analytic",
            idempotency_key="test-ingest-1",
        )

        assert result["node"]["kind"] == "Inspiration"
        assert "status" not in result["node"]
        assert result["relations_created"]
        relation = result["relations_created"][0]

        edited_node = store.update_node(
            result["node"]["id"],
            {"title": "人工修改后的标题", "tags": ["人工", "修改"]},
        )
        assert edited_node["title"] == "人工修改后的标题"
        assert edited_node["tags"] == ["人工", "修改"]

        edited_relation = store.update_relation(
            relation["id"],
            {"relation_type": "supports", "confidence": 0.91, "reason": "人工调整"},
        )
        assert edited_relation["relation_type"] == "supports"
        assert edited_relation["confidence"] == 0.91

        expansion = store.create_expansion(
            center_node=store.get_node(result["node"]["id"]),
            prepared=prepare_local("把矛盾识别转化为每周一次的验证行动。"),
            model_id="local-fallback",
        )
        assert expansion["node"]["kind"] == "Idea"
        assert store.stats()["nodes"] == 4
        assert store.stats()["relations"] >= 2
        export = store.export_graph()
        assert export["format"] == "weavemind-graph-v1"
        assert any(vertex["kind"] == "source" for vertex in export["vertices"])
        assert any(edge["relation_type"] == "records" for edge in export["edges"])
    finally:
        store.close()


def test_ingest_is_idempotent(tmp_path: Path) -> None:
    store = GraphStore(tmp_path / "device")
    store.initialize()
    try:
        prepared = prepare_local("同一个灵感只应该保存一次。")
        first = store.ingest(
            text="同一个灵感只应该保存一次。",
            input_mode="touch",
            privacy_level="L1",
            prepared=prepared,
            object_refs=[],
            model_id="local-analytic",
            idempotency_key="same-request",
        )
        second = store.ingest(
            text="同一个灵感只应该保存一次。",
            input_mode="touch",
            privacy_level="L1",
            prepared=prepared,
            object_refs=[],
            model_id="local-analytic",
            idempotency_key="same-request",
        )
        assert first["duplicate"] is False
        assert second["duplicate"] is True
        assert store.stats()["nodes"] == 3
        assert store.stats()["sources"] == 2
    finally:
        store.close()


def test_ladybug_graph_survives_restart(tmp_path: Path) -> None:
    data_dir = tmp_path / "device"
    store = GraphStore(data_dir)
    store.initialize()
    try:
        prepared = prepare_local("图数据库需要在重启后保留顶点和边。")
        result = store.ingest(
            text="图数据库需要在重启后保留顶点和边。",
            input_mode="touch",
            privacy_level="L1",
            prepared=prepared,
            object_refs=[],
            model_id="local-analytic",
            idempotency_key="persist-graph",
        )
        node_id = result["node"]["id"]
    finally:
        store.close()

    reopened = GraphStore(data_dir)
    reopened.initialize()
    try:
        assert reopened.get_node(node_id)["title"] == prepared["title"]
        assert reopened.stats()["nodes"] == 3
    finally:
        reopened.close()


@pytest.mark.skipif(not shutil.which("openssl"), reason="openssl is required")
def test_encrypted_snapshot_round_trip(tmp_path: Path) -> None:
    store = GraphStore(tmp_path / "device")
    store.initialize()
    try:
        store.write_object(b"demo-image-bytes", "jpg")
        snapshot = create_encrypted_snapshot(
            store,
            passphrase="correct-horse-demo",
            target_kind="local",
        )
        snapshot_path = store.sync_dir / snapshot["snapshot_name"]
        envelope = snapshot_path.read_bytes()

        assert envelope.startswith(b"WMENC1")
        assert "个人知识管理".encode() not in envelope
        verification = verify_encrypted_snapshot(snapshot_path, "correct-horse-demo")
        assert verification["status"] == "ok"
        assert verification["node_count"] == 2
        assert verification["object_count"] == 1

        with pytest.raises(ValueError, match="口令错误|完整性"):
            verify_encrypted_snapshot(snapshot_path, "wrong-password")
    finally:
        store.close()


def test_http_api_minimum_flow(tmp_path: Path) -> None:
    application = DemoApplication(tmp_path / "device")
    handler = type("TestDemoHandler", (DemoHandler,), {"application": application})
    try:
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    except PermissionError:
        application.store.close()
        pytest.skip("当前沙箱禁止创建本地监听套接字")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_port}"
    try:
        with urllib.request.urlopen(f"{base_url}/api/health", timeout=5) as response:
            health = json.loads(response.read().decode("utf-8"))
        assert health["status"] == "ok"
        assert health["storage"]["database_type"] == "LadybugDB"

        body = json.dumps(
            {
                "text": "让松果CAM 自动发现知识矛盾并形成验证行动。",
                "privacy_level": "L1",
                "allow_external": False,
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            f"{base_url}/api/ingest",
            data=body,
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            ingested = json.loads(response.read().decode("utf-8"))
        assert ingested["node"]["title"]
        assert ingested["processing"]["model"] == "local-analytic"

        node_id = ingested["node"]["id"]
        update_request = urllib.request.Request(
            f"{base_url}/api/nodes/{node_id}",
            data=json.dumps({"title": "HTTP 人工修改"}).encode("utf-8"),
            method="PATCH",
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(update_request, timeout=5) as response:
            updated = json.loads(response.read().decode("utf-8"))
        assert updated["title"] == "HTTP 人工修改"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
        application.store.close()


@pytest.mark.skipif(not shutil.which("openssl"), reason="openssl is required")
def test_webdav_sync_uploads_only_ciphertext(tmp_path: Path) -> None:
    received: dict[str, object] = {}

    class PutHandler(BaseHTTPRequestHandler):
        def do_PUT(self) -> None:
            size = int(self.headers["Content-Length"])
            received["content"] = self.rfile.read(size)
            received["authorization"] = self.headers.get("Authorization")
            self.send_response(201)
            self.end_headers()

        def log_message(self, *_args: object) -> None:
            return

    try:
        server = ThreadingHTTPServer(("127.0.0.1", 0), PutHandler)
    except PermissionError:
        pytest.skip("当前沙箱禁止创建本地监听套接字")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    store = GraphStore(tmp_path / "device")
    store.initialize()
    expected_auth = "Basic " + b64encode(b"demo:secret").decode("ascii")
    try:
        snapshot = create_encrypted_snapshot(
            store,
            passphrase="correct-horse-demo",
            target_kind="webdav",
            webdav_url=f"http://127.0.0.1:{server.server_port}/dav/",
            username="demo",
            password="secret",
        )
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
        store.close()

    content = received["content"]
    assert isinstance(content, bytes)
    assert content.startswith(b"WMENC1")
    assert received["authorization"] == expected_auth
    assert snapshot["target_kind"] == "webdav"
    assert snapshot["target_ref"].endswith(".wmsync")


def test_external_model_openai_compatible_call(tmp_path: Path) -> None:
    received: dict[str, object] = {}

    class ModelHandler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            size = int(self.headers["Content-Length"])
            body = json.loads(self.rfile.read(size).decode("utf-8"))
            received["body"] = body
            system_prompt = body["messages"][0]["content"]
            if "关系判断器" in system_prompt:
                content_value = {
                    "relations": [
                        {
                            "target_node_id": "node_seed_1",
                            "relation_type": "supports",
                            "confidence": 0.88,
                            "reason": "外部模型自动判断",
                        }
                    ]
                }
            else:
                content_value = {
                    "title": "设备端模型整理",
                    "summary": "外部模型测试摘要",
                    "content": "外部模型测试正文",
                    "tags": ["设备端", "模型"],
                }
            payload = {
                "choices": [
                    {"message": {"content": json.dumps(content_value, ensure_ascii=False)}}
                ]
            }
            content = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def log_message(self, *_args: object) -> None:
            return

    try:
        server = ThreadingHTTPServer(("127.0.0.1", 0), ModelHandler)
    except PermissionError:
        pytest.skip("当前沙箱禁止创建本地监听套接字")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        model = ExternalModel(
            base_url=f"http://127.0.0.1:{server.server_port}/v1",
            api_key="test-key",
            model="test-model",
        )
        prepared, model_id, error = model.prepare(
            "测试外部模型",
            prepare_local("测试外部模型"),
            None,
        )
        relations, relation_model, relation_error = model.discover_relations(
            prepared,
            [
                {
                    "id": "node_seed_1",
                    "title": "知识节点",
                    "summary": "知识关系",
                    "tags": ["知识"],
                }
            ],
        )
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)

    assert model_id == "test-model"
    assert error is None
    assert prepared["title"] == "设备端模型整理"
    assert received["body"]["model"] == "test-model"
    assert relation_model == "test-model"
    assert relation_error is None
    assert relations[0]["relation_type"] == "supports"
