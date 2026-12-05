import {
  createContext,
  type ReactNode,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";

export type Language = "zh" | "en";

const WORKFLOW_LABELS: Record<string, string> = {
  expand: "发散",
  deepen: "深化",
  critique: "批判",
  fusion: "融合",
  research: "研究",
};

export function workflowLabelKey(type: string) {
  return WORKFLOW_LABELS[type] ?? type;
}

const ENGLISH: Record<string, string> = {
  "总览": "Overview",
  "任务中心": "Tasks",
  "主题中心": "Topics",
  "素材库": "Materials",
  "报告中心": "Reports",
  "设置中心": "Settings",
  "灵感图谱": "Inspiration Graph",
  "实时事件已连接": "Live events connected",
  "正在连接事件流": "Connecting to event stream",
  "退出登录": "Sign out",
  "主导航": "Main navigation",
  "语言": "Language",
  "中文": "中文",
  "English": "English",
  "正在连接本地知识空间…": "Connecting to your local knowledge space…",
  "无法连接后端：{message}": "Cannot connect to the backend: {message}",
  "演化时间线": "Evolution Timeline",
  "每一次图谱变化都来自持久化后端事件。": "Every graph change comes from a persisted backend event.",
  "今天，灵感继续生长。": "Ideas keep growing today.",
  "观察知识网络的变化，检查自动准入质量，或从一个节点开始新的探索。":
    "Observe your knowledge network, inspect admission quality, or start a new exploration from any node.",
  "打开图谱": "Open Graph",
  "知识节点": "Knowledge Nodes",
  "长期知识资产": "Long-term knowledge assets",
  "已建关系": "Relations",
  "跨想法的真实连接": "Meaningful connections across ideas",
  "自动隔离异常": "Quarantined Candidates",
  "历史候选或异常状态": "Historical or anomalous candidates",
  "工作流": "Workflows",
  "自动准入与人工修正": "Automatic admission with manual correction",
  "从一个想法继续探索": "Continue from an idea",
  "选中任意节点，查看它的来源、指纹、关系评分和主题归属。自动结果通过质量门控后进入长期知识，并允许随时人工修正。":
    "Select any node to inspect its sources, fingerprint, relation scores, and topics. Automatic results enter long-term knowledge only after quality gates and remain editable.",
  "选择一个中心节点": "Choose a center node",
  "查看 {count} 条隔离关系": "Inspect {count} quarantined relations",
  "创建一条新的灵感": "Capture a new idea",
  "灵感收件箱": "Inspiration Inbox",
  "输入文字和文件中提取的文字生成知识节点；原始图片、音视频和文档统一收录到素材库。":
    "Text and text extracted from files become knowledge nodes; original images, audio, video, and documents stay in the material library.",
  "{count} 条来源": "{count} sources",
  "记录一个新想法": "Capture a new idea",
  "现在想到什么？可以是一段观察、问题、矛盾或方案…":
    "What is on your mind? An observation, question, contradiction, or proposal…",
  "隐私等级": "Privacy level",
  "正在接收…": "Receiving…",
  "提交灵感": "Submit idea",
  "上传文件或媒体": "Upload a file or media",
  "选择一个文件": "Choose a file",
  "Markdown、文本、图片、语音或文档，最大 20 MB":
    "Markdown, text, image, audio, or document, up to 20 MB",
  "补充说明（可选）": "Optional note",
  "正在安全保存…": "Saving securely…",
  "上传并建立来源": "Upload and create source",
  "最近摄入": "Recent ingestions",
  "未命名来源": "Untitled source",
  "{count} 个媒体对象已保存": "{count} media objects saved",
  "还没有来源记录，提交第一条灵感开始。": "No sources yet. Submit your first idea to begin.",
  "来源 {id} 已接收并开始整理": "Source {id} received and queued for processing",
  "文件 {name} 已收录到素材库": "File {name} added to the material library",
  "AI 工作台": "AI Workbench",
  "以当前节点为上下文启动持久任务。所有产出先成为候选，不会直接污染正式知识。":
    "Launch durable workflows from a center node. Outputs pass admission before entering formal knowledge.",
  "{count} 排队": "{count} queued",
  "选择中心灵感": "Choose a center idea",
  "中心节点": "Center node",
  "研究目标": "Research objective",
  "任务已创建：{id}": "Task created: {id}",
  "启动工作流": "Start workflow",
  "产生新的探索方向": "Generate new exploration directions",
  "拆解机制与条件": "Break down mechanisms and conditions",
  "寻找漏洞与反例": "Find weaknesses and counterexamples",
  "组合多个观点": "Combine multiple perspectives",
  "生成结构化研究报告": "Generate a structured research report",
  "围绕当前节点寻找值得验证的方向": "Find directions worth validating around the current node",
  "任务由持久 Job 表驱动，刷新页面或重启 API 后仍可查询阶段与结果。":
    "Tasks are durable and remain queryable after page refreshes or API restarts.",
  "{count} 个任务": "{count} tasks",
  "全部任务": "All tasks",
  "还没有任务。可从 AI 工作台启动一次探索。": "No tasks yet. Start an exploration from the AI Workbench.",
  "选择任务查看阶段": "Select a task to inspect its stages",
  "这里会显示 DAG 步骤、重试记录和任务事件。": "DAG steps, retries, and task events appear here.",
  "{type} 工作流": "{type} workflow",
  "结果摘要": "Result summary",
  "没有结果摘要": "No result summary",
  "任务正在推进…": "Task is progressing…",
  "Worker 领取任务后会创建 DAG 步骤。": "The worker creates DAG steps after claiming the task.",
  "取消任务": "Cancel task",
  "重新排队": "Retry",
  "排队中": "Queued",
  "已领取": "Claimed",
  "执行中": "Running",
  "等待重试": "Waiting to retry",
  "等待用户补充": "Waiting for user input",
  "已过期": "Expired",
  "已完成": "Completed",
  "失败": "Failed",
  "已取消": "Cancelled",
  "终止": "Dead letter",
  "知识点关系需要可追溯的来源与证据。": "Knowledge relations need traceable sources and evidence.",
  "尚未实现的功能": "Unavailable feature",
  "后续阶段接入": "Available in a later stage",
  "报告关联触发节点、任务、证据快照和候选方向，可下载为 Markdown。":
    "Reports connect the triggering node, task, evidence snapshot, and candidate directions, and can be downloaded as Markdown.",
  "{count} 份报告": "{count} reports",
  "研究报告": "Research Reports",
  "完成一次 AI 工作流后会自动生成报告。": "A report is generated automatically after an AI workflow completes.",
  "下一步行动": "Next action",
  "添加一个最小行动承诺": "Add a minimum action commitment",
  "添加": "Add",
  "下载 Markdown": "Download Markdown",
  "真实引用": "Verified Citations",
  "用户手动节点，无外部来源": "Manually created node with no external sources",
  "选择一份报告": "Select a report",
  "报告正文、引用与下载入口会显示在这里。": "Report content, citations, and downloads appear here.",
  "打开 {name}": "Open {name}",
  "图片、音视频和原始文档集中保存在这里；文字内容才进入知识节点。":
    "Images, audio, video, and original documents are stored here; only text enters knowledge nodes.",
  "{count} 个素材": "{count} materials",
  "素材库还是空的": "The material library is empty",
  "从图谱的“新建灵感”上传图片、语音、视频或文档后，原始素材会出现在这里。":
    "Upload images, audio, video, or documents from New Idea in the graph to see materials here.",
  "图片": "Image",
  "音频": "Audio",
  "视频": "Video",
  "文档": "Document",
  "文件": "File",
  "已隔离": "Quarantined",
  "先匹配已有主题；不存在时创建根节点，并链接已有相关知识。":
    "Reuse a similar topic when possible; otherwise create a root and link related knowledge.",
  "{count} 个主题": "{count} topics",
  "解析或创建主题": "Resolve or create a topic",
  "主题名称": "Topic name",
  "主题说明": "Topic description",
  "正在匹配…": "Matching…",
  "解析主题": "Resolve topic",
  "{action}主题「{title}」，链接 {count} 个节点。": "{action} topic “{title}” and linked {count} nodes.",
  "已复用": "Reused",
  "已创建": "Created",
  "合并相似主题": "Merge Similar Topics",
  "被合并主题": "Source topic",
  "目标主题": "Target topic",
  "请选择": "Select",
  "合并主题": "Merge topics",
  "质量分参考：{score}": "Quality score: {score}",
  "成员：{count} · 稳定性：{stability}": "Members: {count} · Stability: {stability}",
  "常规设置": "General",
  "QQ 绑定、数据边界与模型": "QQ binding, data boundaries, and models",
  "质量控制": "Quality",
  "自动准入与关系评分": "Admission and relation scoring",
  "自动生长": "Autonomous Growth",
  "深度、数量与扩散边界": "Depth, volume, and growth boundaries",
  "统一管理连接、模型、质量门控与自动生长边界。":
    "Manage connections, models, quality gates, and growth boundaries.",
  "设置分类": "Settings categories",
  "随身捕获入口": "Mobile Capture",
  "QQ 已绑定": "QQ connected",
  "尚未绑定 QQ": "QQ not connected",
  "撤销": "Revoke",
  "生成一次性绑定码": "Generate one-time pairing code",
  "在 QQ 私聊中发送": "Send in a QQ private chat",
  "10 分钟内有效 · {time}": "Valid for 10 minutes · {time}",
  "OpenClaw 只作为消息通道，不持有 LadybugDB、SQLite 或任意 Cypher 权限。":
    "OpenClaw is only a message channel and has no LadybugDB, SQLite, or Cypher access.",
  "数据边界": "Data Boundaries",
  "浏览器与 QQ 共用知识核心": "Browser and QQ share one knowledge core",
  "同一用户、节点、任务与治理队列。": "The same users, nodes, tasks, and governance queues.",
  "L3 默认禁止外发": "L3 is blocked from external transmission",
  "模型路由无法绕过任务隐私策略。": "Model routing cannot bypass task privacy policy.",
  "内部服务凭据隔离": "Internal service credential isolation",
  "Worker 与 Bridge 不读取用户会话 Cookie。": "Workers and the bridge never read user session cookies.",
  "多模型交叉验证": "Multi-model Cross-validation",
  "{count} 个模型": "{count} models",
  "交叉验证已启用": "Cross-validation enabled",
  "当前仅单模型本地降级": "Single local fallback model",
  "Key 已配置": "Key configured",
  "Key 未配置": "Key missing",
  "未配置 API Key 时不会调用外部模型，也不会产生外部模型费用。":
    "Without an API key, no external model is called and no external cost is incurred.",
  "显示名称": "Display name",
  "模型名": "Model name",
  "Key 已配置，留空保留": "Key configured; leave blank to keep",
  "移除": "Remove",
  "添加模型": "Add model",
  "保存 Provider 配置": "Save provider configuration",
  "API Key 只写入本机 `data/model_providers.json`（权限 600），不会通过读取接口返回。":
    "API keys are stored only in local data/model_providers.json (mode 600) and are never returned by the read API.",
  "数据管理与备份": "Data Management and Backup",
  "所有业务数据保存在当前电脑。完整备份与恢复需先停止 API/Worker，然后运行 `scripts/backup.py` 与 `scripts/restore.py`。":
    "All business data stays on this computer. Stop the API and Worker before running scripts/backup.py or scripts/restore.py.",
  "导出我的数据": "Export my data",
  "匿名化来源文本": "Anonymize source text",
  "永久删除全部数据": "Permanently delete all data",
  "这会永久删除当前用户的全部本地数据，确定继续吗？":
    "This permanently deletes all local data for the current user. Continue?",
  "正式节点": "Formal nodes",
  "正式关系": "Formal relations",
  "自动隔离节点": "Quarantined nodes",
  "自动隔离关系": "Quarantined relations",
  "自动关系评分": "Automatic Relation Scores",
  "无附加理由": "No additional reason",
  "暂无评分关系。": "No scored relations yet.",
  "准入与抑制记录": "Admission and Suppression Log",
  "抑制候选与算法版本": "Suppressed Candidates and Algorithm Versions",
  "置信度 {score}": "Confidence {score}",
  "暂无抑制候选。": "No suppressed candidates.",
  "单次最多节点": "Max nodes per run",
  "单次最多关系": "Max relations per run",
  "AI 自主深度": "Autonomous depth",
  "用户请求深度": "User-requested depth",
  "最低关联度": "Minimum association score",
  "最低价值分": "Minimum value score",
  "最大重复度": "Maximum redundancy",
  "每日用户节点预算": "Daily user node budget",
  "每日主题节点预算": "Daily topic node budget",
  "节点冷却小时": "Node cooldown hours",
  "主题冷却小时": "Topic cooldown hours",
  "每父节点子节点上限": "Max children per parent",
  "主题质量暂停阈值": "Topic quality pause threshold",
  "候选自动归档天数": "Candidate archive days",
  "自动生长当前已暂停。已有正式关系仍保留，可随时恢复受控扩展。":
    "Autonomous growth is paused. Existing formal relations remain and growth can resume safely.",
  "自动模式已开启：AI 会直接建立正式关系，并在设定边界内继续生成和扩展节点，无需逐条人工确认。":
    "Autonomous mode is on: AI creates admitted relations and expands within configured limits without per-item confirmation.",
  "恢复自动生长": "Resume growth",
  "暂停自动生长": "Pause growth",
  "节点": "Nodes",
  "主题": "Topics",
  "关系": "Relations",
  "排队任务": "Queued tasks",
  "生长边界": "Growth Boundaries",
  "保存边界": "Save boundaries",
  "被边界阻止的候选": "Candidates Blocked by Boundaries",
  "关联度 {association} · 价值 {value}":
    "Association {association} · Value {value}",
  "暂无被抑制候选。": "No suppressed candidates.",
  "知识治理中心": "Knowledge Governance",
  "候选内容只有经过确认或规则校验后，才会进入长期知识图谱。":
    "Candidates enter the long-term graph only after confirmation or rule validation.",
  "待处理": "Pending",
  "候选节点": "Candidate Nodes",
  "候选关系": "Candidate Relations",
  "没有待审核节点。": "No nodes awaiting review.",
  "没有待审核关系。": "No relations awaiting review.",
  "关系置信度 {score}": "Relation confidence {score}",
  "尚无人工说明": "No manual note",
  "确认": "Confirm",
  "拒绝": "Reject",
  "新节点进入图谱": "New node added",
  "节点发生更新": "Node updated",
  "发现候选关系": "Candidate relation discovered",
  "关系治理状态更新": "Relation status updated",
  "真实演化事件": "Persisted Evolution Events",
  "尚无事件。创建或编辑节点后会出现在这里。":
    "No events yet. Create or edit a node to see events here.",
  "让想法之间": "Let ideas",
  "真正发生连接": "truly connect",
  "捕获灵感、发现关系、审查证据，并观察知识如何持续演化。":
    "Capture inspiration, discover relations, verify evidence, and watch knowledge evolve.",
  "欢迎回来": "Welcome back",
  "进入图谱工作台": "Enter the graph workspace",
  "用户名": "Username",
  "密码": "Password",
  "输入本地账号密码": "Enter your local account password",
  "正在验证…": "Verifying…",
  "登录": "Sign in",
  "数据保存在你的本地工作区": "Your data stays in your local workspace",
  "登录失败，请稍后重试": "Sign-in failed. Please try again.",
  "请求失败": "Request failed",
  "搜索节点…": "Search nodes…",
  "新建灵感": "New idea",
  "筛选": "Filter",
  "展示演化过程": "Replay evolution",
  "退出演化": "Exit replay",
  "最新报告": "Latest report",
  "{nodes} 节点 · {relations} 关系": "{nodes} nodes · {relations} relations",
  "关系类型": "Relation type",
  "全部": "All",
  "最低关联度 {score}": "Minimum association {score}",
  "全部主题": "All topics",
  "来源 ID": "Source ID",
  "输入来源 ID": "Enter source ID",
  "更新时间": "Updated",
  "全部时间": "Any time",
  "最近 24 小时": "Last 24 hours",
  "最近 7 天": "Last 7 days",
  "最近 30 天": "Last 30 days",
  "请点击目标节点以建立关系": "Select a target node to create a relation",
  "取消": "Cancel",
  "编辑节点": "Edit node",
  "已进入连线模式，请选择目标节点": "Relation mode active. Choose a target node.",
  "从此节点建立关系": "Connect from this node",
  "合并已选节点": "Merge selected nodes",
  "拆分节点": "Split node",
  "关闭": "Close",
  "匹配 {count} 个节点": "{count} matching nodes",
  "实时演化": "Live Evolution",
  "暂停演化": "Pause replay",
  "继续演化": "Resume replay",
  "演化进度": "Replay progress",
  "图谱开始": "Graph origin",
  "AI 工作流": "AI Workflows",
  "隐藏 AI 工作流": "Hide AI workflows",
  "记录灵感": "Capture Inspiration",
  "输入文字，或上传文件并补充标签…": "Enter text, or upload a file and add a label…",
  "选择图片、音视频或文档": "Choose an image, audio, video, or document",
  "文件会等待下一条文字或语音作为标签":
    "The file waits for the next text or voice message to become its label",
  "更换": "Replace",
  "浏览": "Browse",
  "移除附件": "Remove attachment",
  "写入收件箱": "Add to inbox",
  "关闭提示": "Dismiss notice",
  "拖动面板": "Drag panel",
  "隐藏节点面板": "Hide node panel",
  "关联素材": "Linked materials",
  "主题归属（最多三个）": "Topics (up to three)",
  "保存主题归属": "Save topics",
  "版本": "Version",
  "隐私": "Privacy",
  "指纹": "Fingerprint",
  "来源": "Sources",
  "质量": "Quality",
  "来源与执行历史": "Source and execution history",
  "版本快照": "Version snapshot",
  "回滚": "Roll back",
  "保存": "Save",
  "主题根节点受保护": "Topic root is protected",
  "删除": "Delete",
  "隐藏关系面板": "Hide relation panel",
  "编辑关系": "Edit relation",
  "类型": "Type",
  "理由": "Reason",
  "置信度：{score}%": "Confidence: {score}%",
  "关联度": "Association",
  "语义": "Semantic",
  "词法": "Lexical",
  "证据": "Evidence",
  "图结构": "Graph structure",
  "模型": "Model",
  "矛盾惩罚": "Contradiction penalty",
  "校准": "Calibration",
  "状态": "Status",
  "归档关系": "Archive relation",
  "反转方向": "Reverse direction",
  "主题成员关系由主题归纳服务维护，请在主题中心调整主题归属。":
    "Topic membership is maintained by topic induction. Adjust topics in the Topics center.",
  "暂无可回放的持久化演化事件": "No persisted evolution events are available.",
  "已启动 {type} 工作流，报告完成后会显示下载链接":
    "Started the {type} workflow. A download link appears when the report is ready.",
  "灵感已进入处理队列": "Idea added to the processing queue",
  "用户在星云画布上手动建立关系": "Relation created manually on the graph canvas",
  "关系已建立，可点击边继续编辑": "Relation created. Select the edge to edit it.",
  "所选节点已合并": "Selected nodes merged",
  "拆分后的新节点标题": "Title of the split node",
  "分支": "Branch",
  "已取消拆分": "Split cancelled",
  "从“{title}”拆分出的独立方向。": "An independent direction split from “{title}”.",
  "另一方向": "Another Direction",
  "请编辑这一拆分方向的具体内容。": "Edit the details of this split direction.",
  "节点已拆分并保留版本历史": "Node split with version history preserved",
  "图谱画布拖动布局": "Layout changed by dragging on the graph canvas",
  "节点已更新": "Node updated",
  "节点及连接关系已删除": "Node and connected relations deleted",
  "关系已更新": "Relation updated",
  "图谱画布内编辑": "Edited in graph canvas",
  "图谱画布内编辑关系": "Relation edited in graph canvas",
  "反转关系方向": "Relation direction reversed",
  "围绕当前节点生成一份结构化研究报告":
    "Generate a structured research report around the current node",
  "扩展新方向": "Explore new directions",
  "拆解机制条件": "Break down mechanisms and conditions",
  "寻找漏洞反例": "Find weaknesses and counterexamples",
  "组合观点方案": "Combine ideas into a solution",
  "生成研究报告": "Generate research report",
  "发散": "Diverge",
  "深化": "Deepen",
  "批判": "Critique",
  "融合": "Fuse",
  "研究": "Research",
  "知识图谱画布": "Knowledge graph canvas",
  "暂停物理引擎": "Pause physics",
  "启动物理引擎": "Enable physics",
  "放大": "Zoom in",
  "缩小": "Zoom out",
  "重置视图": "Reset view",
  "打开": "Open",
  "数据导出失败": "Data export failed",
};

interface I18nContextValue {
  language: Language;
  setLanguage: (language: Language) => void;
  toggleLanguage: () => void;
  t: (text: string, variables?: Record<string, string | number>) => string;
}

const I18nContext = createContext<I18nContextValue | null>(null);

function initialLanguage(): Language {
  const stored = window.localStorage.getItem("weavemind-language");
  if (stored === "en" || stored === "zh") return stored;
  return window.navigator.language.toLowerCase().startsWith("en") ? "en" : "zh";
}

export function I18nProvider({ children }: { children: ReactNode }) {
  const [language, setLanguageState] = useState<Language>(initialLanguage);

  useEffect(() => {
    window.localStorage.setItem("weavemind-language", language);
    document.documentElement.lang = language === "zh" ? "zh-CN" : "en";
    document.title =
      language === "zh"
        ? "WeaveMind · 灵感知识图谱"
        : "WeaveMind · Inspiration Knowledge Graph";
  }, [language]);

  const value = useMemo<I18nContextValue>(
    () => ({
      language,
      setLanguage: setLanguageState,
      toggleLanguage: () =>
        setLanguageState((current) => (current === "zh" ? "en" : "zh")),
      t: (text, variables) => {
        let translated = language === "en" ? ENGLISH[text] ?? text : text;
        for (const [key, value] of Object.entries(variables ?? {})) {
          translated = translated.replaceAll(`{${key}}`, String(value));
        }
        return translated;
      },
    }),
    [language],
  );

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n() {
  const value = useContext(I18nContext);
  if (!value) throw new Error("useI18n must be used inside I18nProvider");
  return value;
}

export function LanguageToggle({ compact = false }: { compact?: boolean }) {
  const { language, toggleLanguage, t } = useI18n();
  return (
    <button
      aria-label={t("语言")}
      className={compact ? "language-toggle compact" : "language-toggle"}
      onClick={toggleLanguage}
      title={language === "zh" ? "Switch to English" : "切换到中文"}
      type="button"
    >
      <span className={language === "zh" ? "active" : ""}>中</span>
      <span className={language === "en" ? "active" : ""}>EN</span>
    </button>
  );
}
