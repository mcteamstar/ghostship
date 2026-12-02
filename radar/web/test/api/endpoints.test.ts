import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  agentsUrl,
  fetchAgents,
  fetchFleet,
  fetchMailActivity,
  fetchMailSubjects,
  MAIL_ACTIVITY_URL,
  mailSubjectsUrl,
  refreshAuthUrl,
} from "../../src/api/endpoints";
import { MAIL_ACTIVITY_TIMEOUT_MS, REQUEST_TIMEOUT_MS, RequestError } from "../../src/api/request";
import { isFleetPayload, isMailActivityPayload, isMailSubjectsPayload } from "../../src/api/guards";
import { MAILBOX_ORDER } from "../../src/api/types";

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

function fullMailboxes(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  const mailboxes: Record<string, unknown> = {};
  for (const name of MAILBOX_ORDER) mailboxes[name] = [];
  return { ...mailboxes, ...overrides };
}

describe("endpoint URLs", () => {
  it("encodes the crew id in every per-crew path", () => {
    expect(agentsUrl("we ird/id")).toBe("/api/crews/we%20ird%2Fid/agents");
    expect(mailSubjectsUrl("alpha")).toBe("/api/crews/alpha/mail-subjects");
    expect(refreshAuthUrl("alpha")).toBe("/api/crews/alpha/auth/refresh");
    expect(MAIL_ACTIVITY_URL).toBe("/api/crews/mail-activity");
  });
});

describe("payload guards", () => {
  it("accepts a fleet payload whose crews all carry an id and status", () => {
    expect(isFleetPayload({ crews: [{ crew_id: "alpha", status: "running" }] })).toBe(true);
    expect(isFleetPayload({ crews: [] })).toBe(true);
  });

  it("rejects a fleet payload without a crews list or with a crew missing its id", () => {
    expect(isFleetPayload({})).toBe(false);
    expect(isFleetPayload({ crews: {} })).toBe(false);
    expect(isFleetPayload({ crews: [{ status: "running" }] })).toBe(false);
  });

  it("requires all eight mailboxes as lists of strings", () => {
    expect(isMailSubjectsPayload({ mailboxes: fullMailboxes({ ghost: ["hi"] }) })).toBe(true);
    const missing = fullMailboxes();
    delete missing.captain;
    expect(isMailSubjectsPayload({ mailboxes: missing })).toBe(false);
    expect(isMailSubjectsPayload({ mailboxes: fullMailboxes({ ghost: [42] }) })).toBe(false);
    expect(isMailSubjectsPayload({ mailboxes: fullMailboxes({ ghost: "hi" }) })).toBe(false);
    expect(isMailSubjectsPayload({ error: "x" })).toBe(false);
  });

  it("requires a complete activity window and 60 nonnegative buckets for available crews", () => {
    const payload = {
      window_start: "2026-11-20T10:00:00Z",
      window_end: "2026-11-20T11:00:00Z",
      bucket_seconds: 60,
      crews: [{ crew_id: "alpha", available: true, retained_total: 2, buckets: Array(60).fill(0) }],
    };
    expect(isMailActivityPayload(payload)).toBe(true);
    expect(isMailActivityPayload({ ...payload, crews: [{ crew_id: "alpha", available: false }] })).toBe(true);
    expect(isMailActivityPayload({ ...payload, bucket_seconds: 30 })).toBe(false);
    expect(isMailActivityPayload({ ...payload, crews: [{ ...payload.crews[0], buckets: [0] }] })).toBe(false);
    expect(isMailActivityPayload({ ...payload, crews: [{ ...payload.crews[0], retained_total: -1 }] })).toBe(false);
  });
});

describe("typed fetchers", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("returns the fleet when the payload has the expected shape", async () => {
    fetchMock.mockResolvedValue(json({ crews: [{ crew_id: "alpha", status: "running" }] }));
    const fleet = await fetchFleet();
    expect(fleet.crews[0]?.crew_id).toBe("alpha");
    expect(fetchMock.mock.calls[0]?.[0]).toBe("/api/crews");
  });

  it("fails a fleet response of the wrong shape instead of showing it as empty", async () => {
    fetchMock.mockResolvedValue(json({ message: "maintenance" }));
    const error = await fetchFleet().catch((e: unknown) => e);
    expect(error).toBeInstanceOf(RequestError);
    expect((error as RequestError).kind).toBe("http-error");
    expect((error as RequestError).message).toBe("Unexpected fleet response");
  });

  it("fails agents of the wrong shape instead of showing them as empty", async () => {
    fetchMock.mockResolvedValueOnce(json({ tasks: [] }));
    await expect(fetchAgents("alpha")).rejects.toThrow("Unexpected agents response");
  });

  it("fetches the mail activity snapshot from the Radar API", async () => {
    const payload = {
      window_start: "2026-11-20T10:00:00Z",
      window_end: "2026-11-20T11:00:00Z",
      bucket_seconds: 60,
      crews: [{ crew_id: "alpha", available: false }],
    };
    fetchMock.mockResolvedValue(json(payload));
    await expect(fetchMailActivity()).resolves.toEqual(payload);
    expect(fetchMock.mock.calls[0]?.[0]).toBe(MAIL_ACTIVITY_URL);
  });

  it("keeps mail activity requests alive beyond the ordinary API timeout", async () => {
    vi.useFakeTimers();
    let signal: AbortSignal | undefined;
    try {
      fetchMock.mockImplementation((_url: string, init: RequestInit) => new Promise((_resolve, reject) => {
        signal = init.signal as AbortSignal;
        signal.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
      }));

      const request = fetchMailActivity().catch((error: unknown) => error);
      await vi.advanceTimersByTimeAsync(REQUEST_TIMEOUT_MS + 1);
      expect(signal?.aborted).toBe(false);
      await vi.advanceTimersByTimeAsync(MAIL_ACTIVITY_TIMEOUT_MS - REQUEST_TIMEOUT_MS - 2);
      expect(signal?.aborted).toBe(false);
      await vi.advanceTimersByTimeAsync(1);
      expect(signal?.aborted).toBe(true);
      await expect(request).resolves.toMatchObject({ kind: "network", message: "Request timed out" });
    } finally {
      vi.useRealTimers();
    }
  });

  it("rejects a malformed activity response instead of interpreting it as zero", async () => {
    fetchMock.mockResolvedValue(json({ crews: [] }));
    await expect(fetchMailActivity()).rejects.toThrow("Unexpected mail activity response");
  });

  it("fails a partial mailbox payload rather than showing partial data", async () => {
    const partial = fullMailboxes();
    delete partial.admiral;
    fetchMock.mockResolvedValue(json({ mailboxes: partial }));
    await expect(fetchMailSubjects("alpha")).rejects.toThrow("Unexpected mailbox response");
  });

  it("passes a caller's cancel signal to the request", async () => {
    fetchMock.mockResolvedValue(json({ agents: [] }));
    const controller = new AbortController();
    await fetchAgents("alpha", { signal: controller.signal });
    const init = fetchMock.mock.calls[0]?.[1] as RequestInit;
    expect(init.signal).toBeDefined();
  });
});
