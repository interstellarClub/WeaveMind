export interface QQEvent {
  provider: "qqbot";
  account_id: string;
  event_id: string;
  sender_open_id: string;
  conversation_id: string;
  conversation_type: "c2c" | "group";
  message_type: "text" | "mixed";
  text: string;
  attachments: Array<{
    media_id: string;
    media_type: "image" | "audio" | "video" | "document";
    filename: string;
    mime_type: string;
    temporary_ref: string;
  }>;
  received_at: string;
}

export interface OutboxMessage {
  id: string;
  channel: string;
  recipient: string;
  payload: Record<string, unknown>;
  retry_count: number;
}

export interface QQCommand {
  event_id: string;
  account_id: string;
  sender_open_id: string;
  conversation_id: string;
  action: "expand" | "deepen" | "critique" | "fusion" | "research" | "interpret";
  targets: string[];
  original_text: string;
}

export interface QQEventResult {
  accepted: boolean;
  paired?: boolean;
  awaiting_label?: boolean;
  source_id?: string;
  task_id?: string;
  task_url?: string;
}

export class WeaveMindClient {
  constructor(
    private readonly baseUrl: string,
    private readonly token: string,
  ) {}

  private async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const response = await fetch(`${this.baseUrl.replace(/\/$/, "")}${path}`, {
      ...init,
      headers: {
        "X-Internal-Token": this.token,
        ...(init.body instanceof FormData
          ? {}
          : { "Content-Type": "application/json" }),
        ...init.headers,
      },
    });
    if (!response.ok) {
      throw new Error(`WeaveMind bridge request failed: ${response.status}`);
    }
    if (response.status === 204) return undefined as T;
    return (await response.json()) as T;
  }

  sendQQEvent(event: QQEvent) {
    return this.request<QQEventResult>("/internal/v1/channel-events/qq", {
      method: "POST",
      body: JSON.stringify(event),
    });
  }

  sendQQCommand(command: QQCommand) {
    return this.request<{
      accepted: boolean;
      reply: string;
      action?: string;
      task_id?: string;
      node_ids?: string[];
    }>("/internal/v1/commands/qq", {
      method: "POST",
      body: JSON.stringify(command),
    });
  }

  claimOutbox(workerId: string, limit = 20) {
    return this.request<OutboxMessage[]>(
      `/internal/v1/outbox/claim?worker_id=${encodeURIComponent(workerId)}&limit=${limit}`,
    );
  }

  acknowledge(messageId: string, success: boolean, error?: string) {
    return this.request<{ ok: boolean }>(
      `/internal/v1/outbox/${encodeURIComponent(messageId)}/ack`,
      {
        method: "POST",
        body: JSON.stringify({ success, error }),
      },
    );
  }
}

