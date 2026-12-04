import { WeaveMindClient, type QQCommand, type QQEvent } from "./fastapi-client.js";
import { execFile } from "node:child_process";
import { promisify } from "node:util";

const execFileAsync = promisify(execFile);

interface QQHookContext {
  runId?: string;
  sessionId?: string;
  sessionKey?: string;
  channel?: string;
  accountId?: string;
  chatId?: string;
  senderId?: string;
}

interface QQHookEvent {
  cleanedBody: string;
}

interface BridgeConfig {
  baseUrl?: string;
  internalToken?: string;
  workerId?: string;
}

interface PluginApi {
  pluginConfig: Record<string, unknown>;
  on(
    name: "before_agent_reply",
    handler: (
      event: QQHookEvent,
      ctx: QQHookContext,
    ) => Promise<{ handled: boolean; reply?: { text: string }; reason?: string } | undefined>,
    options?: { eligibleTriggers?: ["user"]; timeoutMs?: number },
  ): void;
}

interface PluginEntry {
  id: string;
  name: string;
  description: string;
  register(api: PluginApi): void;
}

function definePluginEntry<T extends PluginEntry>(entry: T): T {
  return entry;
}

function eventId(ctx: QQHookContext, text: string): string {
  const source = ctx.runId ?? ctx.sessionId ?? `${ctx.chatId ?? "qq"}:${Date.now()}`;
  const digest = Array.from(text)
    .reduce((value, char) => (value * 33 + char.charCodeAt(0)) >>> 0, 5381)
    .toString(16);
  return `${source}:${digest}`;
}

const imageExtensions = new Set(["png", "jpg", "jpeg", "gif", "webp", "heic", "heif"]);
const audioExtensions = new Set(["mp3", "wav", "ogg", "m4a", "aac", "amr", "silk"]);
const videoExtensions = new Set(["mp4", "mov", "webm", "mkv", "avi", "m4v"]);

const mimeTypes: Record<string, string> = {
  png: "image/png",
  jpg: "image/jpeg",
  jpeg: "image/jpeg",
  gif: "image/gif",
  webp: "image/webp",
  heic: "image/heic",
  heif: "image/heif",
  mp3: "audio/mpeg",
  wav: "audio/wav",
  ogg: "audio/ogg",
  m4a: "audio/mp4",
  aac: "audio/aac",
  amr: "audio/amr",
  silk: "audio/silk",
  mp4: "video/mp4",
  mov: "video/quicktime",
  webm: "video/webm",
  mkv: "video/x-matroska",
  avi: "video/x-msvideo",
  m4v: "video/x-m4v",
  pdf: "application/pdf",
  doc: "application/msword",
  docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  txt: "text/plain",
  md: "text/markdown",
};

function extensionFromPath(path: string): string {
  const cleanPath = path.split(/[?#]/, 1)[0];
  return cleanPath.toLowerCase().split(".").pop() || "";
}

function mediaTypeFromPath(path: string): QQEvent["attachments"][number]["media_type"] {
  const extension = extensionFromPath(path);
  if (imageExtensions.has(extension)) return "image";
  if (audioExtensions.has(extension)) return "audio";
  if (videoExtensions.has(extension)) return "video";
  return "document";
}

function attachment(path: string, index: number, typeHint?: string) {
  const filename =
    path.split(/[\\/]/).pop()?.split(/[?#]/, 1)[0] ||
    `attachment-${index + 1}`;
  const extension = extensionFromPath(path);
  return {
    media_id: `${index}:${filename}`,
    media_type:
      typeHint === "image"
        ? "image"
        : typeHint === "audio"
          ? "audio"
          : mediaTypeFromPath(path),
    filename,
    mime_type: mimeTypes[extension] ?? "application/octet-stream",
    temporary_ref: path,
  } satisfies QQEvent["attachments"][number];
}

function pathsFromLine(body: string, label: string): string[] {
  const paths: string[] = [];
  const pattern = new RegExp(`^\\s*-\\s*${label}:\\s*(.+)$`, "gim");
  for (const match of body.matchAll(pattern)) {
    paths.push(
      ...match[1]
        .split(/,\s*/)
        .map((path) => path.trim())
        .filter(Boolean),
    );
  }
  return paths;
}

export function mediaAttachments(body: string): QQEvent["attachments"] {
  const references: Array<{ path: string; typeHint?: string }> = [
    ...pathsFromLine(body, "Images").map((path) => ({ path, typeHint: "image" })),
    ...pathsFromLine(body, "Voice").map((path) => ({ path, typeHint: "audio" })),
    ...Array.from(body.matchAll(/\[Attachment:\s*([^\]\r\n]+)\]/gi)).map(
      (match) => ({ path: match[1].trim() }),
    ),
    ...Array.from(body.matchAll(/\[media attached:\s*([^\]\r\n]+)\]/gi)).map(
      (match) => ({ path: match[1].trim() }),
    ),
  ];
  const unique = new Map<string, { path: string; typeHint?: string }>();
  for (const reference of references) {
    if (reference.path) unique.set(reference.path, reference);
  }
  return Array.from(unique.values()).map((reference, index) =>
    attachment(reference.path, index, reference.typeHint),
  );
}

export function textFromQQBody(body: string): string {
  const transcriptLines = pathsFromLine(body, "ASR");
  const voiceMarkers = Array.from(
    body.matchAll(/\[voice:\s*([^\]]+)\]/gi),
    (match) => match[1].trim(),
  ).filter(Boolean);
  const cleanedBody = body
    .replace(/^\s*-\s*(?:Images|Voice|ASR):\s*.+$/gim, "")
    .replace(/\[Attachment:\s*[^\]\r\n]+\]/gi, "")
    .replace(/\[media attached:\s*[^\]\r\n]+\]/gi, "")
    .replace(/\[(?:image|file)(?::[^\]]*)?\]/gi, "")
    .replace(/\[video\]/gi, "")
    .replace(/\[voice(?::[^\]]*)?\]/gi, "")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
  return [...transcriptLines, ...voiceMarkers, cleanedBody]
    .filter(Boolean)
    .join("\n");
}

export type ParsedQQCommand =
  | {
      kind: "command";
      action: QQCommand["action"];
      targets: string[];
    }
  | {
      kind: "unknown";
      reply: string;
    };

const commandAliases: Array<{
  action: QQCommand["action"];
  words: string[];
}> = [
  { action: "expand", words: ["发散", "扩展", "展开", "expand"] },
  { action: "deepen", words: ["深化", "深挖", "深入", "deepen"] },
  { action: "critique", words: ["批判", "批评", "审查", "critique"] },
  { action: "fusion", words: ["融合", "合并", "fusion"] },
  { action: "research", words: ["研究", "调研", "research"] },
];

export function parseQQCommand(text: string): ParsedQQCommand | null {
  if (!text.startsWith("::")) return null;
  const body = text.slice(2).trim();
  if (!body) {
    return { kind: "unknown", reply: "请在 :: 后输入操作，例如 ::深化 节点标题。" };
  }
  const match = body.match(/^(\S+)\s*(.*)$/);
  if (!match) {
    return { kind: "unknown", reply: "无法识别该操作。" };
  }
  const word = match[1].toLowerCase();
  const targetText = match[2].trim();
  const alias = commandAliases.find((item) =>
    item.words.some((candidate) => candidate.toLowerCase() === word),
  );
  if (!alias) {
    return {
      kind: "unknown",
      reply:
        "不存在相应操作。可用操作：::发散、::深化、::批判、::融合、::研究。",
    };
  }
  if (!targetText) {
    return {
      kind: "unknown",
      reply: `请在操作后提供节点标题，例如 ::${alias.words[0]} 关系质量。`,
    };
  }
  const targets = targetText
    .split(/[,，、]|(?:\s+和\s+)/)
    .map((item) => item.trim())
    .filter(Boolean);
  return { kind: "command", action: alias.action, targets };
}

export default definePluginEntry({
  id: "weavemind-fastapi-bridge",
  name: "WeaveMind FastAPI Bridge",
  description: "Route OpenClaw QQ turns into WeaveMind FastAPI.",
  register(api) {
    const config = api.pluginConfig as BridgeConfig;
    const client = new WeaveMindClient(
      config.baseUrl ?? "http://127.0.0.1:8000",
      config.internalToken ?? "development-internal-token",
    );
    const workerId = config.workerId ?? "openclaw-bridge";

    const deliverOutbox = async () => {
      const messages = await client.claimOutbox(workerId);
      for (const message of messages) {
        try {
          const text = [
            String(message.payload.text ?? ""),
            String(message.payload.download_url ?? ""),
          ]
            .filter(Boolean)
            .join("\n");
          if (!text) continue;
          const target = `qqbot:c2c:${message.recipient}`;
          await execFileAsync(
            process.env.OPENCLAW_CLI ??
              `${process.env.HOME}/.npm-global/bin/openclaw`,
            [
              "message",
              "send",
              "--channel",
              "qqbot",
              "--target",
              target,
              "--message",
              text,
              "--json",
            ],
            { timeout: 20_000 },
          );
          await client.acknowledge(message.id, true);
        } catch (error) {
          await client.acknowledge(
            message.id,
            false,
            error instanceof Error ? error.message : "outbox delivery failed",
          );
        }
      }
    };
    const outboxTimer = setInterval(() => {
      void deliverOutbox();
    }, 5_000) as unknown as { unref?: () => void };
    outboxTimer.unref?.();

    api.on(
      "before_agent_reply",
      async (event, ctx) => {
        if (ctx.channel !== "qqbot") return undefined;
        const attachments = mediaAttachments(event.cleanedBody);
        const text = textFromQQBody(event.cleanedBody);
        if (!text && !attachments.length) return undefined;
        const command = parseQQCommand(text);
        if (command) {
          if (command.kind === "unknown") {
            return { handled: true, reply: { text: command.reply } };
          }
          try {
            const result = await client.sendQQCommand({
              event_id: eventId(ctx, text),
              account_id: ctx.accountId ?? "qq-main",
              sender_open_id: ctx.senderId ?? ctx.chatId ?? "unknown",
              conversation_id: ctx.chatId ?? ctx.sessionKey ?? "qq-conversation",
              action: command.action,
              targets: command.targets,
              original_text: text,
            });
            return { handled: true, reply: { text: result.reply } };
          } catch (error) {
            return {
              handled: true,
              reply: {
                text: `指令执行失败：${error instanceof Error ? error.message : "unknown error"}`,
              },
            };
          }
        }
        const qqEvent: QQEvent = {
          provider: "qqbot",
          account_id: ctx.accountId ?? "qq-main",
          event_id: eventId(ctx, text),
          sender_open_id: ctx.senderId ?? ctx.chatId ?? "unknown",
          conversation_id: ctx.chatId ?? ctx.sessionKey ?? "qq-conversation",
          conversation_type: "c2c",
          message_type: text ? (attachments.length ? "mixed" : "text") : "text",
          text,
          attachments,
          received_at: new Date().toISOString(),
        };
        try {
          const result = (await client.sendQQEvent(qqEvent)) as {
            paired?: boolean;
            source_id?: string;
            task_id?: string;
          };
          return {
            handled: true,
            reply: {
              text: result.paired
                ? "QQ 已成功绑定 WeaveMind。"
                : `WeaveMind 已收到，正在处理。任务 ${result.task_id ?? result.source_id ?? ""}`,
            },
          };
        } catch (error) {
          return {
            handled: true,
            reply: {
              text: `WeaveMind 暂时不可用：${error instanceof Error ? error.message : "unknown error"}`,
            },
          };
        }
      },
      { eligibleTriggers: ["user"], timeoutMs: 15000 },
    );
  },
});
