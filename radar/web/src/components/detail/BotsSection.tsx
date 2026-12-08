import { useState, useEffect } from "react";
import { getJson } from "../../api/request";
import type { Crew } from "../../api/types";
import { useSnapshot } from "../../detail/useSnapshot";
import { SnapshotControls } from "./SnapshotControls";
import { FailedSection } from "./states";

interface ReportMeta {
  report_id: string;
  verdict: string;
  created_at: string;
  type: string;
  dashboard_url: string;
}

interface ReportsPayload {
  reports: ReportMeta[];
  supported: boolean;
  denied?: boolean;
  has_more: boolean;
}

function BotReports({ crewId, role }: { crewId: string; role: string }) {
  const [payload, setPayload] = useState<ReportsPayload | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(false);
    getJson<ReportsPayload>(
      `/api/crews/${encodeURIComponent(crewId)}/bots/${encodeURIComponent(role)}/reports`,
    )
      .then((data) => { if (!cancelled) setPayload(data); })
      .catch(() => { if (!cancelled) setError(true); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [crewId, role]);

  if (loading) return <p className="state">Loading reports…</p>;
  if (error) return <p className="state">Could not fetch reports.</p>;
  if (!payload) return null;
  if (!payload.supported) return <p className="state">Report history not supported by this gateway.</p>;
  if (payload.denied) return <p className="state">Report access denied or unavailable.</p>;
  if (payload.reports.length === 0) return <p className="state">No reports published.</p>;

  return (
    <ul className="report-list">
      {payload.reports.map((r) => (
        <li key={r.report_id}>
          <span className="report-verdict">{r.verdict}</span>
          {" · "}
          <span className="report-date">{new Date(r.created_at).toLocaleString()}</span>
          {" · "}
          <a href={r.dashboard_url} target="_blank" rel="noopener noreferrer">
            View in dashboard
          </a>
        </li>
      ))}
      {payload.has_more && <li className="state">More reports available in the dashboard.</li>}
    </ul>
  );
}

interface Bot {
  role: string;
  slug: string | null;
  enrollment: "verified" | "unverified";
}

interface BotRoster {
  bots: Bot[];
  inventory_known: boolean;
  crew_instance: string | null;
  dashboard_port: number | null;
}

async function readBots(crewId: string, signal?: AbortSignal): Promise<BotRoster> {
  const roster = await getJson<BotRoster>(`/api/crews/${encodeURIComponent(crewId)}/bots`, { signal });
  if (!Array.isArray(roster?.bots)) throw new Error("Invalid Bot roster");
  return roster;
}

export function BotsSection({ crew }: { crew: Crew }) {
  const { snapshot, error, pending, refresh } = useSnapshot(crew.crew_id, readBots);
  const [opening, setOpening] = useState(false);
  const [notice, setNotice] = useState("");
  const roster = snapshot?.data;
  const running = crew.status === "running";
  const canOpen = running && !!crew.dashboard_url && !!roster?.dashboard_port && !!roster.crew_instance;

  async function openBot(bot: Bot) {
    if (!roster?.crew_instance || !roster.dashboard_port || !crew.dashboard_url || !bot.slug || opening) return;
    setOpening(true);
    setNotice("");
    try {
      const current = await readBots(crew.crew_id);
      const sameBot = current.bots.some(row =>
        row.role === bot.role && row.slug === bot.slug && row.enrollment === "verified");
      if (!sameBot || current.crew_instance !== roster.crew_instance || current.dashboard_port !== roster.dashboard_port) {
        setNotice("Crew dashboard changed. Check the refreshed roster and open the Bot again.");
        await refresh();
        return;
      }
      const url = new URL("/members", crew.dashboard_url);
      if (!["https:", "http:"].includes(url.protocol)) throw new Error("Invalid dashboard URL");
      if (Number(url.port) !== current.dashboard_port) throw new Error("Dashboard port changed");
      url.search = new URLSearchParams({
        member: bot.slug,
        gs_bot_crew: crew.crew_id,
        gs_bot_instance: roster.crew_instance,
        gs_bot_port: String(current.dashboard_port),
      }).toString();
      window.location.assign(url);
    } catch {
      setNotice("Could not open this Bot. Check the refreshed roster and try again.");
      await refresh();
    } finally {
      setOpening(false);
    }
  }

  return <section aria-label="Bots">
    <h3>Bots</h3>
    <SnapshotControls label="Bots" receivedAt={snapshot?.receivedAt} refresh={refresh}
      pending={pending} failed={!!error} />
    {error && <FailedSection error={error} unavailable={roster
      ? "Could not refresh Bots. Showing the last successful roster." : "Bot roster unavailable."} />}
    {notice && <p role="status">{notice}</p>}
    {running && !crew.dashboard_url && <p className="state">No crew dashboard assigned.</p>}
    {!running && <p className="state">{crew.status === "stopped"
      ? "Crew is asleep. Live Bot status is unavailable." : "Live Bot status is unavailable."}</p>}
    {roster?.bots.length === 0 && <p className="state">{roster.inventory_known
      ? "No Bots deployed." : "No saved Bot enrollment."}</p>}
    {!!roster?.bots.length && <ul>
      {roster.bots.map(bot => <li key={bot.role}>
        <strong>{bot.role}</strong>{" · "}
        {bot.enrollment === "verified" ? running ? "Verified" : "Last verified" : "Unverified"}
        {canOpen && bot.enrollment === "verified" && bot.slug &&
          <button type="button" className="radar-action" disabled={opening}
            onClick={() => void openBot(bot)}>Open {bot.role}</button>}
        {running && bot.enrollment === "verified" && bot.slug && (
          <details className="bot-reports">
            <summary>Reports</summary>
            <BotReports crewId={crew.crew_id} role={bot.role} />
          </details>
        )}
      </li>)}
    </ul>}
  </section>;
}
