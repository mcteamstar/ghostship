import { useCallback, useEffect, useRef, useState } from "react";
import { fetchMailActivity } from "../api/endpoints";
import { toRequestError, type RequestError } from "../api/request";
import type { MailActivityPayload } from "../api/types";

export const MAIL_ACTIVITY_POLL_MS = 60_000;

export type MailActivityFetcher = (signal: AbortSignal) => Promise<MailActivityPayload>;

export interface MailActivityState {
  data: MailActivityPayload | null;
  lastSuccessAt: number | null;
  error: RequestError | null;
  pending: boolean;
  refresh: () => Promise<void>;
}

const defaultFetcher: MailActivityFetcher = (signal) => fetchMailActivity({ signal });

/** Polls activity independently, retaining the last complete snapshot after a failed refresh. */
export function useMailActivity(fetcher: MailActivityFetcher = defaultFetcher): MailActivityState {
  const [state, setState] = useState<Omit<MailActivityState, "refresh">>({
    data: null,
    lastSuccessAt: null,
    error: null,
    pending: true,
  });
  const request = useRef<AbortController | null>(null);

  const refresh = useCallback(async () => {
    if (request.current) return;
    const controller = new AbortController();
    request.current = controller;
    setState((previous) => ({ ...previous, pending: true }));
    try {
      const data = await fetcher(controller.signal);
      if (controller.signal.aborted) return;
      setState({ data, lastSuccessAt: Date.now(), error: null, pending: false });
    } catch (cause) {
      if (!controller.signal.aborted) {
        setState((previous) => ({ ...previous, error: toRequestError(cause), pending: false }));
      }
    } finally {
      if (request.current === controller) request.current = null;
    }
  }, [fetcher]);

  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => void refresh(), MAIL_ACTIVITY_POLL_MS);
    return () => {
      window.clearInterval(timer);
      request.current?.abort();
      request.current = null;
    };
  }, [refresh]);

  return { ...state, refresh };
}
