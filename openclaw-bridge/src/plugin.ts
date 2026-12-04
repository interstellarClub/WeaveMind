import { WeaveMindClient, type QQEvent } from "./fastapi-client.js";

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

    api.on(
      "before_agent_reply",
      async (event, ctx) => {
        if (ctx.channel !== "qqbot") return undefined;
        const text = event.cleanedBody.trim();
        if (!text) return undefined;
        const qqEvent: QQEvent = {
          provider: "qqbot",
          account_id: ctx.accountId ?? "qq-main",
          event_id: eventId(ctx, text),
          sender_open_id: ctx.senderId ?? ctx.chatId ?? "unknown",
          conversation_id: ctx.chatId ?? ctx.sessionKey ?? "qq-conversation",
          conversation_type: "c2c",
          message_type: "text",
          text,
          attachments: [],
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
