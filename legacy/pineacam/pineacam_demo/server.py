from __future__ import annotations

import base64
import binascii
import hashlib
import importlib.util
import json
import os
import platform
import socket
import subprocess
import sys
import tempfile
import threading
from datetime import UTC, datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from pineacam_demo import __version__
from pineacam_demo.graph_db import GraphStore, json_dump
from pineacam_demo.local_ai import image_metadata, prepare_local
from pineacam_demo.model_client import ExternalModel
from pineacam_demo.sync import (
    create_encrypted_snapshot,
    crypto_status,
    verify_latest_snapshot,
)

MAX_BODY_BYTES = 15 * 1024 * 1024
MAX_IMAGE_BYTES = 8 * 1024 * 1024
WEB_DIR = Path(__file__).with_name("web")
CAMERA_LOCK = threading.Lock()


class DemoApplication:
    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.store = GraphStore(data_dir)
        self.model = ExternalModel.from_environment()
        self.started_at = datetime.now(UTC).isoformat(timespec="seconds")
        self.store.initialize()

    def status(self) -> dict[str, Any]:
        return {
            "status": "ok",
            "service": "WeaveMind PineaCam Demo",
            "version": __version__,
            "device": {
                "hostname": socket.gethostname(),
                "platform": platform.platform(),
                "started_at": self.started_at,
                "camera_available": importlib.util.find_spec("maix") is not None,
            },
            "storage": {
                "database": str(self.store.graph_path),
                "database_type": "LadybugDB",
                "data_dir": str(self.data_dir),
                **self.store.stats(),
            },
            "model": self.model.status(),
            "crypto": crypto_status(),
            "sync": {
                "latest": (self.store.list_sync_snapshots(1) or [None])[0],
            },
        }

    def graph(self) -> dict[str, Any]:
        return {
            "overview": self.store.stats(),
            "nodes": self.store.list_nodes(),
            "relations": self.store.list_relations(),
        }

    def ingest(self, payload: dict[str, Any]) -> dict[str, Any]:
        text = str(payload.get("text") or "").strip()
        image_data_url = payload.get("image_data_url")
        if not text and not image_data_url:
            raise ValueError("请输入文字或拍摄/选择一张图片")
        privacy_level = str(payload.get("privacy_level") or "L1")
        if privacy_level not in {"L0", "L1", "L2", "L3"}:
            raise ValueError("privacy_level 必须为 L0-L3")
        input_mode = str(payload.get("input_mode") or ("camera" if image_data_url else "touch"))
        if input_mode not in {"camera", "microphone", "touch", "file", "system"}:
            input_mode = "touch"

        object_refs: list[dict[str, Any]] = []
        image_bytes: bytes | None = None
        mime_type = ""
        if image_data_url:
            image_bytes, mime_type = decode_image_data_url(str(image_data_url))
            metadata = image_metadata(image_bytes, mime_type)
            extension = {
                "image/jpeg": "jpg",
                "image/png": "png",
                "image/webp": "webp",
                "image/gif": "gif",
            }.get(mime_type, "bin")
            stored = self.store.write_object(image_bytes, extension)
            object_refs.append(
                {
                    "object_id": stored["object_id"],
                    "kind": "image",
                    "mime_type": mime_type,
                    "size": metadata["size"],
                    "width": metadata["width"],
                    "height": metadata["height"],
                }
            )

        local_prepared = prepare_local(text, object_refs[0] if object_refs else None)
        allow_external = bool(payload.get("allow_external", True))
        model_id = "local-analytic"
        model_error: str | None = None
        relation_model = "local-analytic"
        relation_error: str | None = None
        prepared = local_prepared
        if self.model.enabled and allow_external and privacy_level != "L3":
            prepared, model_id, model_error = self.model.prepare(
                text or "请分析这张图片并提炼一个个人灵感。",
                local_prepared,
                image_data_url if image_bytes else None,
            )
        relation_candidates = None
        if self.model.enabled and allow_external and privacy_level != "L3":
            relation_candidates, relation_model, relation_error = (
                self.model.discover_relations(prepared, self.store.list_nodes())
            )

        idempotency_key = str(payload.get("idempotency_key") or "").strip()
        if not idempotency_key:
            digest_input = json_dump(
                {
                    "text": text,
                    "privacy": privacy_level,
                    "image_sha": object_refs[0]["object_id"] if object_refs else "",
                }
            ).encode("utf-8")
            idempotency_key = hashlib.sha256(digest_input).hexdigest()
        result = self.store.ingest(
            text=text,
            input_mode=input_mode,
            privacy_level=privacy_level,
            prepared=prepared,
            object_refs=object_refs,
            model_id=model_id,
            idempotency_key=idempotency_key,
            relation_candidates=relation_candidates,
        )
        result["processing"] = {
            "model": model_id,
            "external_requested": allow_external and self.model.enabled,
            "external_blocked": privacy_level == "L3",
            "model_error": model_error,
            "relation_model": relation_model,
            "relation_error": relation_error,
            "privacy_level": privacy_level,
        }
        return result

    def expand(self, payload: dict[str, Any]) -> dict[str, Any]:
        node_id = str(payload.get("node_id") or "")
        center = self.store.get_node(node_id)
        if center is None:
            raise KeyError(node_id)
        allow_external = bool(payload.get("allow_external", True))
        related_ids = {
            relation["target_node_id"]
            if relation["source_node_id"] == node_id
            else relation["source_node_id"]
            for relation in self.store.list_relations()
            if relation["source_node_id"] == node_id or relation["target_node_id"] == node_id
        }
        related = [
            node for node in self.store.list_nodes() if node["id"] in related_ids
        ]
        if allow_external and self.model.enabled and center["privacy_level"] != "L3":
            prepared, model_id, model_error = self.model.expand(center, related)
        else:
            from pineacam_demo.local_ai import local_expand

            prepared = local_expand(center)
            model_id = "local-fallback"
            model_error = "L3 内容禁止外发" if center["privacy_level"] == "L3" else None
        result = self.store.create_expansion(
            center_node=center,
            prepared=prepared,
            model_id=model_id,
        )
        result["model"] = model_id
        result["model_error"] = model_error
        return result

    def sync(self, payload: dict[str, Any]) -> dict[str, Any]:
        passphrase = str(
            payload.get("passphrase")
            or os.getenv("WEAVEMIND_SYNC_PASSPHRASE")
            or "weavemind-demo-sync"
        )
        return create_encrypted_snapshot(
            self.store,
            passphrase=passphrase,
            target_kind=str(payload.get("target_kind") or "local"),
            webdav_url=str(payload.get("webdav_url") or ""),
            username=str(payload.get("username") or ""),
            password=str(payload.get("password") or ""),
        )

    def verify_sync(self, payload: dict[str, Any]) -> dict[str, Any]:
        passphrase = str(
            payload.get("passphrase")
            or os.getenv("WEAVEMIND_SYNC_PASSPHRASE")
            or "weavemind-demo-sync"
        )
        return verify_latest_snapshot(self.store, passphrase)


def decode_image_data_url(value: str) -> tuple[bytes, str]:
    if value.startswith("data:"):
        header, _, encoded = value.partition(",")
        if ";base64" not in header:
            raise ValueError("图片必须使用 base64 data URL")
        mime_type = header[5:].split(";", 1)[0].lower()
    else:
        encoded = value
        mime_type = "image/jpeg"
    if mime_type not in {"image/jpeg", "image/png", "image/webp", "image/gif"}:
        raise ValueError("仅支持 JPEG、PNG、WebP 或 GIF 图片")
    try:
        content = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as error:
        raise ValueError("图片 base64 数据无效") from error
    if not content:
        raise ValueError("图片内容为空")
    if len(content) > MAX_IMAGE_BYTES:
        raise ValueError("图片不能超过 8 MB")
    return content, mime_type


class DemoHandler(BaseHTTPRequestHandler):
    server_version = "WeaveMindPineaCamDemo/0.2"
    application: DemoApplication

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        try:
            if path == "/api/health":
                self._json(self.application.status())
            elif path == "/api/graph":
                self._json(self.application.graph())
            elif path == "/api/status":
                self._json(self.application.status())
            elif path == "/api/sources":
                self._json({"sources": self.application.store.list_sources()})
            elif path == "/api/syncs":
                snapshots = self.application.store.list_sync_snapshots()
                self._json({"snapshots": snapshots})
            elif path == "/api/camera/status":
                self._json(
                    {
                        "available": importlib.util.find_spec("maix") is not None,
                        "mode": "maix-camera",
                    }
                )
            elif path.startswith("/api/"):
                self._error(HTTPStatus.NOT_FOUND, "not_found", "接口不存在")
            else:
                self._static(path)
        except Exception as error:
            self._exception(error)

    def do_HEAD(self) -> None:
        path = urlparse(self.path).path
        if path in {"/", "/index.html", "/styles.css", "/app.js"}:
            self._static(path, head_only=True)
        elif path in {"/api/health", "/api/status"}:
            content = json_dump(self.application.status()).encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self._security_headers()
            self.end_headers()
        else:
            self._error(HTTPStatus.NOT_FOUND, "not_found", "资源不存在")

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        try:
            if path == "/api/capture":
                self._json(capture_camera(self.application.store))
                return
            payload = self._read_json()
            if path == "/api/ingest":
                self._json(self.application.ingest(payload), HTTPStatus.CREATED)
            elif path == "/api/expand":
                self._json(self.application.expand(payload), HTTPStatus.CREATED)
            elif path == "/api/relations":
                result = self.application.store.create_manual_relation(
                    source_node_id=str(payload.get("source_node_id") or ""),
                    target_node_id=str(payload.get("target_node_id") or ""),
                    relation_type=str(payload.get("relation_type") or ""),
                    confidence=float(payload.get("confidence", 0.7)),
                    reason=str(payload.get("reason") or "人工创建"),
                )
                self._json(result, HTTPStatus.CREATED)
            elif path == "/api/sync":
                self._json(self.application.sync(payload), HTTPStatus.CREATED)
            elif path == "/api/sync/verify":
                self._json(self.application.verify_sync(payload))
            else:
                self._error(HTTPStatus.NOT_FOUND, "not_found", "接口不存在")
        except Exception as error:
            self._exception(error)

    def do_PATCH(self) -> None:
        path = urlparse(self.path).path
        try:
            payload = self._read_json()
            if path.startswith("/api/nodes/"):
                self._json(self.application.store.update_node(path.rsplit("/", 1)[-1], payload))
            elif path.startswith("/api/relations/"):
                self._json(
                    self.application.store.update_relation(path.rsplit("/", 1)[-1], payload)
                )
            else:
                self._error(HTTPStatus.NOT_FOUND, "not_found", "接口不存在")
        except Exception as error:
            self._exception(error)

    def do_DELETE(self) -> None:
        path = urlparse(self.path).path
        try:
            if path.startswith("/api/relations/"):
                self.application.store.delete_relation(path.rsplit("/", 1)[-1])
                self._json({"deleted": True})
            else:
                self._error(HTTPStatus.NOT_FOUND, "not_found", "接口不存在")
        except Exception as error:
            self._exception(error)

    def _read_json(self) -> dict[str, Any]:
        content_length = int(self.headers.get("Content-Length") or "0")
        if content_length <= 0:
            return {}
        if content_length > MAX_BODY_BYTES:
            raise ValueError("请求内容过大")
        content = self.rfile.read(content_length)
        try:
            payload = json.loads(content.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ValueError("请求体必须是 UTF-8 JSON") from error
        if not isinstance(payload, dict):
            raise ValueError("请求体必须是 JSON 对象")
        return payload

    def _static(self, path: str, *, head_only: bool = False) -> None:
        relative = "index.html" if path == "/" else path.lstrip("/")
        candidate = (WEB_DIR / relative).resolve()
        if WEB_DIR.resolve() not in candidate.parents and candidate != WEB_DIR.resolve():
            self._error(HTTPStatus.FORBIDDEN, "forbidden", "禁止访问")
            return
        if not candidate.is_file():
            self._error(HTTPStatus.NOT_FOUND, "not_found", "页面不存在")
            return
        content_type = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
            ".svg": "image/svg+xml",
        }.get(candidate.suffix, "application/octet-stream")
        content = candidate.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self._security_headers()
        self.end_headers()
        if not head_only:
            self.wfile.write(content)

    def _json(self, payload: Any, status: HTTPStatus = HTTPStatus.OK) -> None:
        content = json_dump(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self._security_headers()
        self.end_headers()
        self.wfile.write(content)

    def _error(self, status: HTTPStatus, code: str, message: str) -> None:
        self._json(
            {"error": {"code": code, "message": message}},
            status,
        )

    def _exception(self, error: Exception) -> None:
        if isinstance(error, KeyError):
            self._error(HTTPStatus.NOT_FOUND, "not_found", "对象不存在")
        elif isinstance(error, (ValueError, FileNotFoundError)):
            self._error(HTTPStatus.BAD_REQUEST, "invalid_request", str(error))
        elif isinstance(error, RuntimeError):
            self._error(HTTPStatus.SERVICE_UNAVAILABLE, "service_unavailable", str(error))
        else:
            self._error(HTTPStatus.INTERNAL_SERVER_ERROR, "internal_error", str(error))

    def _security_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data: blob:; "
            "style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'",
        )

    def log_message(self, format_string: str, *args: Any) -> None:
        print(f"{self.address_string()} - {format_string % args}", flush=True)


def capture_camera(store: GraphStore) -> dict[str, Any]:
    if importlib.util.find_spec("maix") is None:
        raise RuntimeError("当前 Python 环境没有 MaixPy，请使用上传图片或通过 MaixPy 启动")
    with CAMERA_LOCK:
        busy_path = Path("/maixapp/modelbest/run/busy")
        busy_created = False
        try:
            if busy_path.parent.exists():
                busy_path.write_text(str(os.getpid()), encoding="utf-8")
                busy_created = True
        except OSError:
            busy_created = False
        capture_path = ""
        try:
            descriptor, capture_path = tempfile.mkstemp(
                prefix="weavemind-capture-",
                suffix=".jpg",
                dir=store.temp_dir,
            )
            os.close(descriptor)
            script = """
import sys
from maix import camera

output_path = sys.argv[1]
cam = camera.Camera(1280, 720, fps=30)
try:
    image = cam.read()
    if image is None:
        raise RuntimeError("camera returned no image")
    with open(output_path, "wb") as output:
        output.write(image.to_jpeg(90).to_bytes())
finally:
    cam.close()
"""
            process = subprocess.run(
                [sys.executable, "-c", script, capture_path],
                capture_output=True,
                timeout=20,
                check=False,
            )
            if process.returncode != 0:
                detail = process.stderr.decode("utf-8", errors="replace").strip()
                raise RuntimeError(detail[-300:] or "camera subprocess failed")
            content = Path(capture_path).read_bytes()
            if not content:
                raise RuntimeError("摄像头未返回图像")
        except subprocess.TimeoutExpired as error:
            raise RuntimeError("摄像头拍摄超时") from error
        except Exception as error:
            if isinstance(error, RuntimeError):
                raise
            raise RuntimeError(f"摄像头拍摄失败：{error}") from error
        finally:
            try:
                if capture_path:
                    Path(capture_path).unlink(missing_ok=True)
            except OSError:
                pass
            if busy_created:
                busy_path.unlink(missing_ok=True)
    metadata = image_metadata(content, "image/jpeg")
    stored = store.write_object(content, "jpg")
    return {
        "image_data_url": f"data:image/jpeg;base64,{base64.b64encode(content).decode('ascii')}",
        "object": {
            "object_id": stored["object_id"],
            **metadata,
        },
    }


def run_server(
    *,
    data_dir: Path,
    host: str = "0.0.0.0",
    port: int = 8000,
) -> None:
    application = DemoApplication(data_dir)
    handler = type(
        "BoundDemoHandler",
        (DemoHandler,),
        {"application": application},
    )
    server = ThreadingHTTPServer((host, port), handler)
    server.daemon_threads = True
    print(
        f"WeaveMind PineaCam Demo listening on http://{host}:{port} "
        f"(data={data_dir})",
        flush=True,
    )
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        application.store.close()
