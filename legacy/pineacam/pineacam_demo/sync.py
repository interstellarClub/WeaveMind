from __future__ import annotations

import base64
import hashlib
import hmac
import io
import json
import os
import shutil
import subprocess
import urllib.error
import urllib.request
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pineacam_demo.graph_db import GraphStore, json_dump

MAGIC = b"WMENC1"
SALT_BYTES = 16
IV_BYTES = 16
MAC_BYTES = 32
KDF_ITERATIONS = 200_000


def crypto_status() -> dict[str, Any]:
    executable = shutil.which("openssl")
    return {
        "available": bool(executable),
        "executable": executable or "",
        "scheme": "PBKDF2-SHA256 + AES-256-CBC + HMAC-SHA256",
    }


def create_encrypted_snapshot(
    store: GraphStore,
    *,
    passphrase: str,
    target_kind: str,
    webdav_url: str = "",
    username: str = "",
    password: str = "",
) -> dict[str, Any]:
    if len(passphrase) < 8:
        raise ValueError("恢复口令至少需要 8 个字符")
    if not shutil.which("openssl"):
        raise RuntimeError("设备缺少 openssl，无法创建加密快照")

    archive = _build_archive(store)
    encrypted = _encrypt(archive, passphrase)
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    snapshot_name = f"weavemind-{timestamp}.wmsync"
    local_path = store.sync_dir / snapshot_name
    local_path.write_bytes(encrypted)
    local_path.chmod(0o600)
    snapshot_hash = hashlib.sha256(encrypted).hexdigest()
    verification = verify_encrypted_snapshot(local_path, passphrase)
    target_ref = str(local_path)

    if target_kind == "webdav":
        if not webdav_url.strip():
            raise ValueError("WebDAV 地址不能为空")
        remote_url = (
            f"{webdav_url.rstrip('/')}/{snapshot_name}"
            if webdav_url.endswith("/")
            else f"{webdav_url.rstrip('/')}/{snapshot_name}"
        )
        _put_webdav(
            remote_url,
            encrypted,
            username=username,
            password=password,
        )
        target_ref = remote_url
    elif target_kind != "local":
        raise ValueError("target_kind 仅支持 local 或 webdav")

    (store.sync_dir / f"{snapshot_name}.sha256").write_text(
        snapshot_hash + "\n",
        encoding="utf-8",
    )
    return store.add_sync_snapshot(
        target_kind=target_kind,
        target_ref=target_ref,
        snapshot_name=snapshot_name,
        snapshot_sha256=snapshot_hash,
        snapshot_size=len(encrypted),
        verification=json_dump(verification),
    )


def verify_latest_snapshot(store: GraphStore, passphrase: str) -> dict[str, Any]:
    if len(passphrase) < 8:
        raise ValueError("恢复口令至少需要 8 个字符")
    snapshots = sorted(store.sync_dir.glob("*.wmsync"), key=lambda path: path.stat().st_mtime)
    if not snapshots:
        raise FileNotFoundError("还没有可验证的加密快照")
    return verify_encrypted_snapshot(snapshots[-1], passphrase)


def verify_encrypted_snapshot(path: Path, passphrase: str) -> dict[str, Any]:
    archive = _decrypt(path.read_bytes(), passphrase)
    with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
        bad_file = bundle.testzip()
        if bad_file:
            raise RuntimeError(f"快照压缩包损坏：{bad_file}")
        manifest = json.loads(bundle.read("manifest.json").decode("utf-8"))
        graph = json.loads(bundle.read("graph.json").decode("utf-8"))
        for item in manifest.get("objects", []):
            entry = f"objects/{item['name']}"
            content = bundle.read(entry)
            if hashlib.sha256(content).hexdigest() != item["sha256"]:
                raise RuntimeError(f"对象校验失败：{entry}")
        if graph.get("format") != "weavemind-graph-v1":
            raise RuntimeError("图快照格式无效")
        vertices = graph.get("vertices", [])
        edges = graph.get("edges", [])
        vertex_ids = [vertex.get("id") for vertex in vertices]
        if len(vertex_ids) != len(set(vertex_ids)):
            raise RuntimeError("图快照包含重复顶点 ID")
        vertex_id_set = set(vertex_ids)
        for edge in edges:
            if (
                edge.get("source_id") not in vertex_id_set
                or edge.get("target_id") not in vertex_id_set
            ):
                raise RuntimeError("图快照包含悬空边")
        node_count = sum(
            vertex.get("kind")
            in {"Inspiration", "Idea", "Viewpoint", "Thought", "Reference"}
            for vertex in vertices
        )
        relation_count = sum(
            edge.get("relation_type") not in {"produces", "records"} for edge in edges
        )
        if node_count != int(manifest["node_count"]):
            raise RuntimeError("节点数量与 manifest 不一致")
        if relation_count != int(manifest["relation_count"]):
            raise RuntimeError("关系数量与 manifest 不一致")
    return {
        "status": "ok",
        "node_count": node_count,
        "relation_count": relation_count,
        "object_count": len(manifest.get("objects", [])),
        "encrypted": True,
        "plaintext_uploaded": False,
        "snapshot": path.name,
    }


def _build_archive(store: GraphStore) -> bytes:
    stats = store.stats()
    buffer = io.BytesIO()
    graph = store.export_graph()
    objects = []
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        bundle.writestr("graph.json", json.dumps(graph, ensure_ascii=False, indent=2))
        for path in sorted(store.object_dir.glob("*")):
            if not path.is_file():
                continue
            content = path.read_bytes()
            digest = hashlib.sha256(content).hexdigest()
            objects.append({"name": path.name, "sha256": digest, "size": len(content)})
            bundle.write(path, f"objects/{path.name}")
        manifest = {
            "format": "weavemind-sync-v2",
            "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "schema_version": 2,
            "database_type": "LadybugDB",
            "node_count": stats["nodes"],
            "relation_count": stats["relations"],
            "source_count": stats["sources"],
            "event_count": stats["events"],
            "objects": objects,
        }
        bundle.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    return buffer.getvalue()


def _derive_keys(passphrase: str, salt: bytes) -> tuple[bytes, bytes]:
    material = hashlib.pbkdf2_hmac(
        "sha256",
        passphrase.encode("utf-8"),
        salt,
        KDF_ITERATIONS,
        dklen=64,
    )
    return material[:32], material[32:]


def _encrypt(content: bytes, passphrase: str) -> bytes:
    salt = os.urandom(SALT_BYTES)
    iv = os.urandom(IV_BYTES)
    encryption_key, mac_key = _derive_keys(passphrase, salt)
    process = subprocess.run(
        [
            "openssl",
            "enc",
            "-aes-256-cbc",
            "-K",
            encryption_key.hex(),
            "-iv",
            iv.hex(),
            "-nosalt",
        ],
        input=content,
        capture_output=True,
        check=False,
    )
    if process.returncode != 0:
        raise RuntimeError(process.stderr.decode("utf-8", errors="replace")[:300])
    header = MAGIC + salt + iv
    mac = hmac.new(mac_key, header + process.stdout, hashlib.sha256).digest()
    return header + mac + process.stdout


def _decrypt(envelope: bytes, passphrase: str) -> bytes:
    minimum = len(MAGIC) + SALT_BYTES + IV_BYTES + MAC_BYTES
    if len(envelope) < minimum or not envelope.startswith(MAGIC):
        raise ValueError("不是有效的 WeaveMind 加密快照")
    offset = len(MAGIC)
    salt = envelope[offset : offset + SALT_BYTES]
    offset += SALT_BYTES
    iv = envelope[offset : offset + IV_BYTES]
    offset += IV_BYTES
    expected_mac = envelope[offset : offset + MAC_BYTES]
    offset += MAC_BYTES
    ciphertext = envelope[offset:]
    encryption_key, mac_key = _derive_keys(passphrase, salt)
    actual_mac = hmac.new(
        mac_key,
        envelope[: len(MAGIC) + SALT_BYTES + IV_BYTES] + ciphertext,
        hashlib.sha256,
    ).digest()
    if not hmac.compare_digest(expected_mac, actual_mac):
        raise ValueError("恢复口令错误或快照完整性校验失败")
    process = subprocess.run(
        [
            "openssl",
            "enc",
            "-d",
            "-aes-256-cbc",
            "-K",
            encryption_key.hex(),
            "-iv",
            iv.hex(),
            "-nosalt",
        ],
        input=ciphertext,
        capture_output=True,
        check=False,
    )
    if process.returncode != 0:
        raise RuntimeError(process.stderr.decode("utf-8", errors="replace")[:300])
    return process.stdout


def _put_webdav(
    url: str,
    content: bytes,
    *,
    username: str,
    password: str,
) -> None:
    headers = {
        "Content-Type": "application/octet-stream",
        "User-Agent": "WeaveMind-PineaCam-Demo/0.2",
    }
    if username or password:
        token = base64.b64encode(f"{username}:{password}".encode()).decode("ascii")
        headers["Authorization"] = f"Basic {token}"
    request = urllib.request.Request(url, data=content, method="PUT", headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            if response.status >= 300:
                raise RuntimeError(f"WebDAV 返回 HTTP {response.status}")
    except urllib.error.HTTPError as error:
        detail = error.read(300).decode("utf-8", errors="replace")
        raise RuntimeError(f"WebDAV HTTP {error.code}: {detail}") from error
