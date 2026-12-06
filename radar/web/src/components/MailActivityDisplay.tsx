import type { MailActivityCrew } from "../api/types";

export function MailActivityDisplay({
  activity,
  loading = false,
}: {
  activity?: MailActivityCrew;
  loading?: boolean;
}) {
  if (!activity || !activity.available) {
    return <span
      className="mail-activity-unavailable"
      aria-label={loading ? "Loading mail count" : "Mail count unavailable"}
      title={loading ? "Loading mail count" : "Mail count unavailable"}
    >
      {loading ? "…" : "—"}
    </span>;
  }

  return (
    <span className="mail-activity-count" aria-label={`Mail ${activity.retained_total}`}>
      {activity.retained_total}
    </span>
  );
}
