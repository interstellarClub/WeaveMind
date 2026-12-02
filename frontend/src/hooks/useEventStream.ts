import { useEffect, useState } from "react";

import type { EventRecord } from "../types";

export function useEventStream(onEvent: (event: EventRecord) => void) {
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    const source = new EventSource("/api/v1/events/stream", {
      withCredentials: true,
    });
    source.onopen = () => setConnected(true);
    source.onerror = () => setConnected(false);
    source.onmessage = (message) => {
      try {
        onEvent(JSON.parse(message.data) as EventRecord);
      } catch {
        // A malformed event is ignored; persisted history remains authoritative.
      }
    };
    return () => source.close();
  }, [onEvent]);

  return connected;
}

