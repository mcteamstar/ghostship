// Runtime checks for the parts of each payload the UI renders. A response that fails
// a check becomes a failed read, never an empty section: the transport always sends
// these shapes, so a mismatch means the response is not what Radar asked for.
import {
  MAILBOX_ORDER,
  type AgentsPayload,
  type FleetPayload,
  type MailActivityPayload,
  type MailSubjectsPayload,
} from "./types";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function isFleetPayload(value: unknown): value is FleetPayload {
  return isRecord(value) && Array.isArray(value.crews) && value.crews.every(
    (crew) => isRecord(crew) && typeof crew.crew_id === "string" && typeof crew.status === "string",
  );
}

export function isAgentsPayload(value: unknown): value is AgentsPayload {
  return isRecord(value) && Array.isArray(value.agents) && value.agents.every(isRecord);
}

/** All eight mailboxes must be present as lists of strings. A partial list is not shown. */
export function isMailSubjectsPayload(value: unknown): value is MailSubjectsPayload {
  if (!isRecord(value) || !isRecord(value.mailboxes)) return false;
  const mailboxes = value.mailboxes;
  return MAILBOX_ORDER.every((name) => {
    const subjects = mailboxes[name];
    return Array.isArray(subjects) && subjects.every((s) => typeof s === "string");
  });
}

/** An available crew must carry a retained total and all 60 one-minute buckets. */
export function isMailActivityPayload(value: unknown): value is MailActivityPayload {
  if (!isRecord(value) || typeof value.window_start !== "string" || typeof value.window_end !== "string") return false;
  const windowStart = Date.parse(value.window_start);
  const windowEnd = Date.parse(value.window_end);
  if (!Number.isFinite(windowStart) || windowEnd - windowStart !== 3_600_000 || value.bucket_seconds !== 60 ||
      !Array.isArray(value.crews)) return false;

  const ids = new Set<string>();
  return value.crews.every((crew) => {
    if (!isRecord(crew) || typeof crew.crew_id !== "string" || !crew.crew_id ||
        ids.has(crew.crew_id) || typeof crew.available !== "boolean") return false;
    ids.add(crew.crew_id);
    if (!crew.available) return true;
    return Number.isSafeInteger(crew.retained_total) && (crew.retained_total as number) >= 0 &&
      Array.isArray(crew.buckets) && crew.buckets.length === 60 &&
      crew.buckets.every((count) => Number.isSafeInteger(count) && count >= 0);
  });
}
