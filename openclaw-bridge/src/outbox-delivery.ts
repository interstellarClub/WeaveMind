import type { OutboxMessage, WeaveMindClient } from "./fastapi-client.js";

export type OutboxSender = (message: OutboxMessage) => Promise<void>;

export class OutboxDelivery {
  constructor(
    private readonly client: WeaveMindClient,
    private readonly workerId: string,
  ) {}

  async deliverOnce(sender: OutboxSender): Promise<number> {
    const messages = await this.client.claimOutbox(this.workerId);
    for (const message of messages) {
      try {
        await sender(message);
        await this.client.acknowledge(message.id, true);
      } catch (error) {
        await this.client.acknowledge(
          message.id,
          false,
          error instanceof Error ? error.message : "unknown delivery error",
        );
      }
    }
    return messages.length;
  }
}

