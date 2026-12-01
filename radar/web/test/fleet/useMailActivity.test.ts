import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { RequestError } from "../../src/api/request";
import type { MailActivityPayload } from "../../src/api/types";
import { MAIL_ACTIVITY_POLL_MS, useMailActivity } from "../../src/fleet/useMailActivity";
import { mailActivity } from "../support/fixtures";

const snapshot = (total: number): MailActivityPayload => {
  const buckets = Array(60).fill(0) as number[];
  buckets[59] = total;
  return mailActivity([{ crew_id: "alpha", available: true, retained_total: total, buckets }]);
};
const outage = () => new RequestError("transport-unreachable", "HTTP 503", 503);

async function advance(ms: number): Promise<void> {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

describe("useMailActivity", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("starts in a loading state and records the first successful snapshot time", async () => {
    const fetcher = vi.fn(async (_signal: AbortSignal) => snapshot(2));
    const { result } = renderHook(() => useMailActivity(fetcher));
    expect(result.current.data).toBeNull();
    expect(result.current.pending).toBe(true);
    await advance(0);
    expect(result.current.data).toEqual(snapshot(2));
    expect(result.current.lastSuccessAt).toBe(Date.now());
    expect(result.current.pending).toBe(false);
  });

  it("polls independently every 60 seconds", async () => {
    const fetcher = vi.fn(async (_signal: AbortSignal) => snapshot(1));
    renderHook(() => useMailActivity(fetcher));
    await advance(0);
    expect(fetcher).toHaveBeenCalledTimes(1);
    await advance(MAIL_ACTIVITY_POLL_MS - 1);
    expect(fetcher).toHaveBeenCalledTimes(1);
    await advance(1);
    expect(fetcher).toHaveBeenCalledTimes(2);
  });

  it("keeps the last good snapshot after failure and replaces it on recovery", async () => {
    const fetcher = vi.fn(async (_signal: AbortSignal) => snapshot(0));
    fetcher.mockResolvedValueOnce(snapshot(2)).mockRejectedValueOnce(outage()).mockResolvedValueOnce(snapshot(5));
    const { result } = renderHook(() => useMailActivity(fetcher));
    await advance(0);
    await advance(MAIL_ACTIVITY_POLL_MS);
    expect(result.current.data).toEqual(snapshot(2));
    expect(result.current.error?.kind).toBe("transport-unreachable");
    await advance(MAIL_ACTIVITY_POLL_MS);
    expect(result.current.data).toEqual(snapshot(5));
    expect(result.current.error).toBeNull();
  });

  it("does not poll after unmount", async () => {
    const fetcher = vi.fn(async (_signal: AbortSignal) => snapshot(1));
    const { unmount } = renderHook(() => useMailActivity(fetcher));
    await advance(0);
    unmount();
    await advance(MAIL_ACTIVITY_POLL_MS * 2);
    expect(fetcher).toHaveBeenCalledTimes(1);
  });
});
