const state = {
  graph: { nodes: [], relations: [], overview: {} },
  selectedNodeId: null,
  selectedRelationId: null,
  capturedImage: null,
  capturedMode: "touch",
  status: null,
};

const $ = (selector) => document.querySelector(selector);

async function api(path, options = {}) {
  const headers = new Headers(options.headers || {});
  if (options.body && typeof options.body !== "string") {
    headers.set("Content-Type", "application/json");
    options.body = JSON.stringify(options.body);
  }
  const response = await fetch(path, { ...options, headers });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(payload.error?.message || `请求失败：HTTP ${response.status}`);
  }
  return payload;
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function formatTime(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("zh-CN", { hour12: false });
}

function setMessage(selector, message, kind = "") {
  const target = $(selector);
  target.textContent = message;
  target.className = `message ${kind}`.trim();
}

async function loadStatus() {
  const status = await api("/api/status");
  state.status = status;
  $("#device-pill").textContent = status.device.camera_available
    ? `松果CAM · ${status.device.hostname}`
    : `本地环境 · ${status.device.hostname}`;
  $("#model-pill").textContent = status.model.enabled ? "外部模型已配置" : "离线模型";
  $("#sync-pill").textContent = status.crypto.available ? "加密同步可用" : "缺少 openssl";
  $("#crypto-badge").textContent = status.crypto.available ? "OPENSSL READY" : "不可用";
  $("#crypto-badge").className = `badge ${status.crypto.available ? "green" : "red"}`;
  $("#processing-model").textContent = status.model.enabled ? "外部模型可选" : "离线分析";
  $("#model-detail").textContent = status.model.model;
  $("#model-hint").textContent = status.model.enabled
    ? `Provider：${status.model.provider}`
    : "未配置外部模型时自动使用 local-analytic";
  $("#db-path").textContent = status.storage.database;
  $("#camera-button").classList.toggle("hidden", !status.device.camera_available);
}

async function loadGraph() {
  state.graph = await api("/api/graph");
  const { overview } = state.graph;
  $("#metric-nodes").textContent = overview.nodes || 0;
  $("#metric-relations").textContent = overview.relations || 0;
  $("#metric-events").textContent = overview.events || 0;
  $("#db-node-count").textContent = overview.nodes || 0;
  $("#db-edge-count").textContent = overview.relations || 0;
  $("#db-source-count").textContent = overview.sources || 0;
  $("#db-event-count").textContent = overview.events || 0;
  renderGraph();
  renderRelations();
  if (
    state.selectedNodeId &&
    !state.graph.nodes.some((node) => node.id === state.selectedNodeId)
  ) {
    state.selectedNodeId = null;
    renderFocus(null);
  } else if (state.selectedNodeId) {
    renderFocus(state.graph.nodes.find((node) => node.id === state.selectedNodeId));
  }
}

function renderGraph() {
  const nodes = state.graph.nodes.slice(0, 12);
  const relations = state.graph.relations;
  const container = $("#graph-nodes");
  const lines = $("#graph-lines");
  container.innerHTML = "";
  lines.innerHTML = "";
  $("#graph-empty").classList.toggle("hidden", nodes.length > 0);
  const positions = new Map();
  nodes.forEach((node, index) => {
    const col = index % 4;
    const row = Math.floor(index / 4);
    const x = 96 + col * 174 + (row % 2) * 12;
    const y = 82 + row * 132;
    positions.set(node.id, { x, y });
    const button = document.createElement("button");
    button.type = "button";
    const kindClass = String(node.kind || "inspiration").toLowerCase();
    button.className =
      `graph-node ${kindClass} ${state.selectedNodeId === node.id ? "selected" : ""}`;
    button.style.left = `${(x / 720) * 100}%`;
    button.style.top = `${(y / 420) * 100}%`;
    button.dataset.nodeId = node.id;
    button.innerHTML = `
      <strong>${escapeHtml(node.title)}</strong>
      <small>${escapeHtml(node.kind)} · ${escapeHtml(node.model_id || "manual")}</small>
    `;
    button.addEventListener("click", () => {
      state.selectedNodeId = node.id;
      renderGraph();
      renderFocus(node);
    });
    container.appendChild(button);
  });

  const svgNs = "http://www.w3.org/2000/svg";
  relations.forEach((relation) => {
    const source = positions.get(relation.source_node_id);
    const target = positions.get(relation.target_node_id);
    if (!source || !target) return;
    const line = document.createElementNS(svgNs, "line");
    line.setAttribute("x1", source.x);
    line.setAttribute("y1", source.y);
    line.setAttribute("x2", target.x);
    line.setAttribute("y2", target.y);
    line.setAttribute("stroke", "#2e7d5a");
    line.setAttribute("stroke-width", "1.8");
    line.setAttribute("stroke-dasharray", "");
    line.setAttribute("opacity", "0.55");
    lines.appendChild(line);
  });
}

function renderFocus(node) {
  const button = $("#expand-button");
  const editButton = $("#edit-node-button");
  if (!node) {
    $("#focus-title").textContent = "选择一个节点";
    $("#focus-summary").textContent = "点击图中的节点，查看摘要并继续深化。";
    $("#focus-tags").innerHTML = "";
    button.disabled = true;
    editButton.disabled = true;
    return;
  }
  $("#focus-title").textContent = node.title;
  $("#focus-summary").textContent = node.summary;
  $("#focus-tags").innerHTML = (node.tags || [])
    .map((tag) => `<span class="tag">${escapeHtml(tag)}</span>`)
    .join("");
  button.disabled = false;
  editButton.disabled = false;
}

function renderRelations() {
  const nodeMap = new Map(state.graph.nodes.map((node) => [node.id, node]));
  const rows = state.graph.relations.slice(0, 12).map((relation) => {
    const source = nodeMap.get(relation.source_node_id)?.title || relation.source_node_id;
    const target = nodeMap.get(relation.target_node_id)?.title || relation.target_node_id;
    return `
      <div class="relation-row">
        <div>
          <strong>${escapeHtml(source)} → ${escapeHtml(target)}</strong>
          <span>${escapeHtml(relation.relation_type)} · ${Math.round(relation.confidence * 100)}%</span>
        </div>
        <button class="button secondary relation-edit" data-relation-id="${relation.id}" type="button">
          编辑
        </button>
      </div>
    `;
  });
  $("#relation-list").innerHTML =
    rows.join("") || '<div class="empty">还没有发现关系。</div>';
  document.querySelectorAll("[data-relation-id]").forEach((button) => {
    button.addEventListener("click", () => openRelationEditor(button.dataset.relationId));
  });
}

async function loadSources() {
  const payload = await api("/api/sources");
  const rows = payload.sources.slice(0, 8).map((source) => {
    const text = source.raw_text || `${source.object_refs?.length || 0} 个媒体对象`;
    return `
      <div class="source-row">
        <p title="${escapeHtml(text)}">${escapeHtml(text)}</p>
        <small>${escapeHtml(source.input_mode)} · ${escapeHtml(source.privacy_level)} · ${formatTime(source.created_at)}</small>
      </div>
    `;
  });
  $("#source-list").innerHTML = rows.join("") || '<div class="empty">还没有来源。</div>';
}

async function loadSyncs() {
  const payload = await api("/api/syncs");
  const rows = payload.snapshots.map(
    (snapshot) => `
      <div class="sync-row">
        <p title="${escapeHtml(snapshot.snapshot_name)}">${escapeHtml(snapshot.snapshot_name)}</p>
        <small>${escapeHtml(snapshot.target_kind)} · ${Math.ceil(snapshot.snapshot_size / 1024)} KB</small>
      </div>
    `,
  );
  $("#sync-list").innerHTML = rows.join("") || '<div class="empty">还没有同步快照。</div>';
}

async function ingest() {
  const button = $("#ingest-button");
  const text = $("#note").value.trim();
  if (!text && !state.capturedImage) {
    setMessage("#ingest-message", "请输入文字或选择一张图片。", "error");
    return;
  }
  button.disabled = true;
  button.textContent = "松果CAM 正在整理…";
  setMessage("#ingest-message", "正在保存原始输入并执行本地预处理。");
  try {
    const result = await api("/api/ingest", {
      method: "POST",
      body: {
        text,
        image_data_url: state.capturedImage,
        privacy_level: $("#privacy-level").value,
        input_mode: state.capturedImage ? state.capturedMode : "touch",
        allow_external: $("#allow-external").checked,
      },
    });
    const reasonCount = result.relations_created?.length || 0;
    const modelNote = result.processing?.model_error
      ? `；外部模型失败，已本地降级：${result.processing.model_error}`
      : "";
    setMessage(
      "#ingest-message",
      `已自动建立 ${reasonCount} 条关系并写入图数据库${modelNote}`,
      "success",
    );
    $("#note").value = "";
    clearImage();
    await Promise.all([loadGraph(), loadSources()]);
  } catch (error) {
    setMessage("#ingest-message", error.message, "error");
  } finally {
    button.disabled = false;
    button.textContent = "整理并写入图谱";
  }
}

function selectImage(file) {
  if (!file) return;
  if (!file.type.startsWith("image/")) {
    setMessage("#ingest-message", "请选择图片文件。", "error");
    return;
  }
  if (file.size > 8 * 1024 * 1024) {
    setMessage("#ingest-message", "图片不能超过 8 MB。", "error");
    return;
  }
  const reader = new FileReader();
  reader.addEventListener("load", () => {
    state.capturedImage = reader.result;
    state.capturedMode = "file";
    $("#preview-image").src = reader.result;
    $("#image-preview").classList.remove("hidden");
    setMessage("#ingest-message", `已选择图片：${file.name}`);
  });
  reader.readAsDataURL(file);
}

function clearImage() {
  state.capturedImage = null;
  state.capturedMode = "touch";
  $("#image-file").value = "";
  $("#preview-image").removeAttribute("src");
  $("#image-preview").classList.add("hidden");
}

async function captureCamera() {
  const button = $("#camera-button");
  button.disabled = true;
  button.textContent = "拍摄中…";
  try {
    const result = await api("/api/capture", { method: "POST" });
    state.capturedImage = result.image_data_url;
    state.capturedMode = "camera";
    $("#preview-image").src = result.image_data_url;
    $("#image-preview").classList.remove("hidden");
    setMessage("#ingest-message", "设备摄像头已拍摄，可继续补充文字后整理。", "success");
  } catch (error) {
    setMessage("#ingest-message", error.message, "error");
  } finally {
    button.disabled = false;
    button.textContent = "设备拍照";
  }
}

async function expandNode() {
  if (!state.selectedNodeId) return;
  const button = $("#expand-button");
  button.disabled = true;
  button.textContent = "AI 深化中…";
  setMessage("#expand-message", "正在结合本地邻域发起深化任务。");
  try {
    const result = await api("/api/expand", {
      method: "POST",
      body: {
        node_id: state.selectedNodeId,
        allow_external: $("#allow-external").checked,
      },
    });
    setMessage(
      "#expand-message",
      `已自动生成深化节点和 evolves_to 关系（${result.model}）。`,
      "success",
    );
    await loadGraph();
  } catch (error) {
    setMessage("#expand-message", error.message, "error");
  } finally {
    button.disabled = false;
    button.textContent = "用 AI 深化这个节点";
  }
}

async function createSync() {
  const button = $("#sync-button");
  const targetKind = $("#sync-target").value;
  button.disabled = true;
  button.textContent = "加密并同步中…";
  setMessage("#sync-message", "正在生成一致性快照、加密并校验。");
  try {
    const result = await api("/api/sync", {
      method: "POST",
      body: {
        target_kind: targetKind,
        webdav_url: $("#webdav-url").value,
        username: $("#webdav-user").value,
        password: $("#webdav-password").value,
        passphrase: $("#sync-passphrase").value,
      },
    });
    setMessage(
      "#sync-message",
      `快照已加密并验证：${result.snapshot_name}`,
      "success",
    );
    await Promise.all([loadSyncs(), loadStatus()]);
  } catch (error) {
    setMessage("#sync-message", error.message, "error");
  } finally {
    button.disabled = false;
    button.textContent = "创建加密快照";
  }
}

async function verifySync() {
  const button = $("#verify-button");
  button.disabled = true;
  button.textContent = "校验中…";
  try {
    const result = await api("/api/sync/verify", {
      method: "POST",
      body: { passphrase: $("#sync-passphrase").value },
    });
    setMessage(
      "#sync-message",
      `完整性校验通过：${result.node_count} 节点，${result.relation_count} 关系，${result.object_count} 对象。`,
      "success",
    );
  } catch (error) {
    setMessage("#sync-message", error.message, "error");
  } finally {
    button.disabled = false;
    button.textContent = "校验最近快照";
  }
}

function openNodeEditor() {
  const node = state.graph.nodes.find((item) => item.id === state.selectedNodeId);
  if (!node) return;
  $("#edit-node-kind").value = node.kind;
  $("#edit-node-title").value = node.title || "";
  $("#edit-node-summary").value = node.summary || "";
  $("#edit-node-content").value = node.content || "";
  $("#edit-node-tags").value = (node.tags || []).join(", ");
  setMessage("#node-edit-message", "");
  $("#node-edit-dialog").showModal();
}

async function saveNodeEdit() {
  if (!state.selectedNodeId) return;
  const button = $("#save-node-button");
  button.disabled = true;
  setMessage("#node-edit-message", "正在写入图数据库…");
  try {
    await api(`/api/nodes/${state.selectedNodeId}`, {
      method: "PATCH",
      body: {
        kind: $("#edit-node-kind").value,
        title: $("#edit-node-title").value.trim(),
        summary: $("#edit-node-summary").value.trim(),
        content: $("#edit-node-content").value.trim(),
        tags: $("#edit-node-tags")
          .value.split(/[,，]/)
          .map((item) => item.trim())
          .filter(Boolean),
      },
    });
    setMessage("#node-edit-message", "节点已更新。", "success");
    await loadGraph();
    $("#node-edit-dialog").close();
  } catch (error) {
    setMessage("#node-edit-message", error.message, "error");
  } finally {
    button.disabled = false;
  }
}

function openRelationEditor(relationId) {
  const relation = state.graph.relations.find((item) => item.id === relationId);
  if (!relation) return;
  state.selectedRelationId = relationId;
  $("#edit-relation-type").value = relation.relation_type;
  $("#edit-relation-confidence").value = relation.confidence;
  $("#edit-relation-reason").value = relation.reason || "";
  setMessage("#relation-edit-message", "");
  $("#relation-edit-dialog").showModal();
}

async function saveRelationEdit() {
  if (!state.selectedRelationId) return;
  const button = $("#save-relation-button");
  button.disabled = true;
  setMessage("#relation-edit-message", "正在更新关系边…");
  try {
    await api(`/api/relations/${state.selectedRelationId}`, {
      method: "PATCH",
      body: {
        relation_type: $("#edit-relation-type").value,
        confidence: Number($("#edit-relation-confidence").value),
        reason: $("#edit-relation-reason").value.trim(),
      },
    });
    setMessage("#relation-edit-message", "关系已更新。", "success");
    await loadGraph();
    $("#relation-edit-dialog").close();
  } catch (error) {
    setMessage("#relation-edit-message", error.message, "error");
  } finally {
    button.disabled = false;
  }
}

async function deleteRelation() {
  if (!state.selectedRelationId) return;
  if (!window.confirm("确认删除这条关系边？节点不会删除。")) return;
  const button = $("#delete-relation-button");
  button.disabled = true;
  try {
    await api(`/api/relations/${state.selectedRelationId}`, { method: "DELETE" });
    await loadGraph();
    $("#relation-edit-dialog").close();
  } catch (error) {
    setMessage("#relation-edit-message", error.message, "error");
  } finally {
    button.disabled = false;
  }
}

function bindEvents() {
  $("#ingest-button").addEventListener("click", ingest);
  $("#image-file").addEventListener("change", (event) => selectImage(event.target.files[0]));
  $("#clear-image").addEventListener("click", clearImage);
  $("#camera-button").addEventListener("click", captureCamera);
  $("#expand-button").addEventListener("click", expandNode);
  $("#edit-node-button").addEventListener("click", openNodeEditor);
  $("#save-node-button").addEventListener("click", saveNodeEdit);
  $("#save-relation-button").addEventListener("click", saveRelationEdit);
  $("#delete-relation-button").addEventListener("click", deleteRelation);
  $("#sync-button").addEventListener("click", createSync);
  $("#verify-button").addEventListener("click", verifySync);
  $("#privacy-level").addEventListener("change", (event) => {
    const blocked = event.target.value === "L3";
    $("#allow-external").disabled = blocked;
    if (blocked) $("#allow-external").checked = false;
  });
  $("#sync-target").addEventListener("change", (event) => {
    $("#webdav-fields").classList.toggle("hidden", event.target.value !== "webdav");
  });
}

async function boot() {
  bindEvents();
  try {
    await Promise.all([loadStatus(), loadGraph(), loadSources(), loadSyncs()]);
  } catch (error) {
    const notice = document.createElement("div");
    notice.className = "card boot-error";
    notice.textContent = `连接失败：${error.message}`;
    document.body.prepend(notice);
  }
  window.setInterval(() => {
    loadStatus().catch(() => {});
  }, 15000);
}

boot();
