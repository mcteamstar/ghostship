import type { FleetPayload } from "../api/types";
import { isActiveCrew } from "../fleet/crewState";

const MiB = 1024 ** 2;
const GiB = 1024 ** 3;

function formatDisk(bytes: number | null | undefined): string {
  if (bytes == null || !Number.isFinite(bytes) || bytes < 0) return "Unavailable";
  if (bytes === 0) return "0 MiB";
  if (bytes < MiB) return "<1 MiB";
  return bytes < GiB ? `${Math.floor(bytes / MiB)} MiB` : `${(bytes / GiB).toFixed(1)} GiB`;
}

/**
 * Show the capacity limit next to the running count when it is available.
 * Use the same running count as the fleet list.
 */
export function FleetSummary({ data }: { data: FleetPayload }) {
  const running = data.crews.filter(isActiveCrew).length;
  const maximum = data.max_active_crews;
  const items: Array<[string, string]> = [
    ["Afloat", maximum == null ? String(running) : `${running} / ${maximum}`],
  ];
  if (data.host_memory_available_gb !== null && data.host_memory_available_gb !== undefined) {
    items.push(["Free Memory", `${data.host_memory_available_gb.toFixed(1)} GB`]);
  }
  items.push(["Free Disk", formatDisk(data.podman_disk_available_bytes)]);
  return (
    <dl className="fleet-summary" aria-label="Fleet summary">
      {items.map(([label, value]) => (
        <div className="summary-item" key={label}>
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}
