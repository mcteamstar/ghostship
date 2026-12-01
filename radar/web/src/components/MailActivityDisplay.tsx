import type { MailActivityCrew } from "../api/types";

function cumulativePoints(buckets: number[]): string {
  let running = 0;
  const cumulative = buckets.map((count) => (running += count));
  const maximum = Math.max(1, ...cumulative);
  return cumulative.map((count, index) => `${index},${18 - (count / maximum) * 16}`).join(" ");
}

export function MailActivityDisplay({
  activity,
  loading = false,
}: {
  activity?: MailActivityCrew;
  loading?: boolean;
}) {
  if (!activity || !activity.available) {
    return <span className="mail-activity-unavailable">
      {loading ? "Loading mail activity…" : "Mail activity unavailable."}
    </span>;
  }

  const lastHour = activity.buckets.reduce((sum, count) => sum + count, 0);
  return (
    <span className="mail-activity">
      <span className="mail-activity-copy">Retained {activity.retained_total} · {lastHour} in last hour</span>
      <svg
        className="mail-activity-sparkline"
        role="img"
        aria-label={`Cumulative mail activity over 60 minutes. Retained total: ${activity.retained_total}. ${lastHour} messages in the last hour`}
        viewBox="0 0 59 20"
        preserveAspectRatio="none"
      >
        <polyline points={cumulativePoints(activity.buckets)} />
      </svg>
    </span>
  );
}
