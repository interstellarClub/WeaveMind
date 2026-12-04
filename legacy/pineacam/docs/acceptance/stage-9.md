# 阶段 9 验收日志：松果CAM 端侧最小 DEMO

- 验收日期：2026-12-04
- 验收范围：端侧输入、预处理、本地存储、候选治理、外部模型接口、
  加密快照、WebDAV 适配器、松果CAM 真机部署
- 开发版：`192.168.117.88`
- 设备系统：Ubuntu 22.04，aarch64，Python 3.13.2
- 部署目录：`/maixapp/apps/weavemind-demo`
- 数据目录：`/root/weavemind-demo-data`
- 服务：`weavemind-demo.service`，已启用并监听 `0.0.0.0:8000`

## 验收结果

| 检查项 | 结果 |
|---|---|
| Python 标准库运行时 | 通过，无需安装第三方依赖 |
| 本机 HTTP 服务 | 通过 |
| 文字输入与本地预处理 | 通过 |
| 标题、摘要、标签生成 | 通过 |
| 候选节点创建 | 通过，状态为 `quarantined` |
| 候选关系发现 | 通过，支持 similar/complementary/tension |
| 人工确认/拒绝 | 通过 |
| 本地 AI 深化 | 通过，生成候选 Idea 与 evolves_to 关系 |
| 外部 OpenAI 兼容接口 | 通过，使用本地模拟服务验证请求与 JSON 解析 |
| 松果CAM 摄像头 | 通过，实拍 1280×720 JPEG |
| 图片内容寻址存储 | 通过 |
| 摄像头图片入图 | 通过，来源与节点均写入本地 SQLite |
| 加密快照 | 通过 |
| 媒体对象进入加密快照 | 通过 |
| 快照完整性验证 | 通过 |
| 错误恢复口令拒绝 | 通过 |
| WebDAV 密文上传 | 通过，使用本地模拟 WebDAV 验证 |
| 局域网访问 | 通过，`http://192.168.117.88:8000` |
| systemd 服务自启动 | 通过，服务 `enabled` 且 `active` |
| MaixPy 动态库环境 | 通过，服务内配置 `LD_LIBRARY_PATH` 后摄像头可用 |

## 自动化验证

```text
.venv/bin/ruff check pineacam_demo device_app backend/tests/test_pineacam_demo.py
All checks passed!

.venv/bin/pytest -q backend/tests/test_pineacam_demo.py
...... [100%]

node --check pineacam_demo/web/app.js
passed
```

## 真机联调

健康检查：

```text
GET http://192.168.117.88:8000/api/health -> 200
status: ok
camera_available: true
crypto.available: true
```

真实摄入：

```text
source: src_3e267d782b464de9a3df
node: node_4fa63fcda5324a2c9ccc
model: local-analytic
relation candidates: 3
```

真实摄像头输入：

```text
POST /api/capture -> 200
mime_type: image/jpeg
size: 60046
width: 1280
height: 720
```

最终加密同步：

```text
snapshot_size: 132422
node_count: 5
relation_count: 8
object_count: 2
encrypted: true
plaintext_uploaded: false
verification: ok
```

## 已知限制

- 未配置真实外部模型 API Key，当前默认使用 `local-analytic`；已通过本地模拟
  OpenAI-compatible 服务验证接口协议。
- WebDAV 已完成本地模拟上传验证，尚未配置真实云盘账户。
- 本 DEMO 使用 SQLite 简化图谱模型。LadybugDB ARM64 真机适配仍需后续验证。
- 当前局域网接口没有登录鉴权，必须在受控测试网络中运行，不能直接暴露公网。
- 浏览器页面已完成静态资源和 API 验证，但当前会话的浏览器自动化宿主不可用，
  未生成浏览器截图。

## 结论

松果CAM 端侧最小 DEMO 已部署并运行。文字、设备摄像头图片、本地预处理、
候选关系治理和加密快照均可在真机完成；外部模型与 WebDAV 通过可替换接口接入。
