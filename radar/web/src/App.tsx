import { ChevronRight, LayoutGrid, LayoutList, Radar, TriangleAlert } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { fetchFleet } from "./api/endpoints";
import type { Crew } from "./api/types";
import { SESSION_EXPIRED_EVENT, redirectToLoginForRememberedKey } from "./auth/rememberedKey";
import { CaptainBadge, StatusBadge } from "./components/Badges";
import { CopyButton } from "./components/CopyButton";
import { FleetFilter } from "./components/FleetFilter";
import { FleetSummary } from "./components/FleetSummary";
import { LogoutControl } from "./components/LogoutControl";
import { MailActivityDisplay } from "./components/MailActivityDisplay";
import { StatusBar } from "./components/StatusBar";
import { Timestamp } from "./components/Timestamp";
import { CrewInspector, type DetailView } from "./components/CrewInspector";
import { Dashboard } from "./components/DashboardLink";
import { captainIsStale, crewComp, matchesFilter, showsGatewayWarning } from "./fleet/crewState";
import { orderFleet, type SortDir } from "./fleet/order";
import { useFleet, type FleetFetcher } from "./fleet/useFleet";
import { useMailActivity, type MailActivityState } from "./fleet/useMailActivity";

const filters = ["All", "Active", "Asleep", "Needs attention"] as const;
type Filter = typeof filters[number];

function MailActivityFreshness({ activity }: { activity: MailActivityState }) {
  const lastSuccess = activity.lastSuccessAt === null ? null : new Date(activity.lastSuccessAt);
  const time = lastSuccess?.toLocaleTimeString();

  if (!activity.data) {
    return <p className="mail-activity-freshness" role="status">
      {activity.error ? "Mail activity unavailable." : "Loading mail activity…"}
    </p>;
  }
  if (activity.error) {
    return <p className="mail-activity-freshness error" role="status">
      Could not refresh mail activity. Showing the last successful snapshot from {time}.
    </p>;
  }
  if (activity.pending) {
    return <p className="mail-activity-freshness" role="status">
      Refreshing mail activity… Last successful snapshot: {time}.
    </p>;
  }
  return <p className="mail-activity-freshness">
    Mail activity refreshed at <time dateTime={lastSuccess?.toISOString()}>{time}</time>
  </p>;
}

function matchesStatus(crew: Crew, filter: Filter) {
  if (filter === "All") return true;
  if (filter === "Active") return crew.status === "running";
  if (filter === "Asleep") return crew.status === "stopped";
  return (crew.status === "running" && showsGatewayWarning(crew)) || captainIsStale(crew.captain, Date.now());
}

function selectedFromHash() {
  return /^#crew=([a-z0-9-]+)$/.exec(window.location.hash)?.[1] ?? null;
}

function browserNavigate(url: string) {
  window.location.href = url;
}

export function App({ fetcher = fetchFleet, navigate = browserNavigate }: {
  fetcher?: FleetFetcher;
  navigate?: (url: string) => void;
}) {
  const [selected, setSelected] = useState(selectedFromHash);
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState<Filter>("All");
  const [sort, setSort] = useState<SortDir>(null);
  const [mode, setMode] = useState<"List" | "Cards">("List");
  const [notice, setNotice] = useState("");
  const [view, setView] = useState<DetailView>("Messages");
  const [focusHeading, setFocusHeading] = useState(false);
  const fleet = useFleet(selected ? 1 : 0, fetcher);
  const mailActivity = useMailActivity();
  const crews = fleet.data?.crews ?? [];
  const mailActivityByCrew = new Map(mailActivity.data?.crews.map(summary => [summary.crew_id, summary] as const) ?? []);
  const previousSelection = useRef<string | null>(null);
  const recoveryRedirected = useRef(false);
  const listScroll = useRef(0);
  const list = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const sync = () => setSelected(selectedFromHash());
    window.addEventListener("hashchange", sync);
    return () => window.removeEventListener("hashchange", sync);
  }, []);

  useEffect(() => {
    const recoverSession = () => {
      if (recoveryRedirected.current) return;
      if (redirectToLoginForRememberedKey(window.location, navigate)) {
        recoveryRedirected.current = true;
      }
    };
    window.addEventListener(SESSION_EXPIRED_EVENT, recoverSession);
    return () => window.removeEventListener(SESSION_EXPIRED_EVENT, recoverSession);
  }, [navigate]);

  useEffect(() => {
    if (!fleet.data) return;
    document.title = `Fleet Radar (${fleet.data.crews.filter(c => c.status === "running").length} active)`;
    if (selected && !fleet.data.crews.some(c => c.crew_id === selected)) {
      history.replaceState(null, "", location.pathname + location.search);
      setNotice("The selected crew is no longer in the fleet.");
      setSelected(null);
    }
  }, [fleet.data, selected]);

  useEffect(() => {
    if (selected) previousSelection.current = selected;
    else if (previousSelection.current) {
      setView("Messages");
      const control = document.getElementById(`inspect-${previousSelection.current}`) ?? document.getElementById("fleet-filter");
      control?.focus({ preventScroll: true });
      if (list.current) list.current.scrollTop = listScroll.current;
      if (window.innerWidth < 1100 && window.scrollY !== listScroll.current) window.scrollTo(0, listScroll.current);
      control?.scrollIntoView?.({ block: "nearest" });
      previousSelection.current = null;
    }
  }, [selected]);

  function select(id: string | null, fromInspector = false) {
    if (!selected) listScroll.current = window.innerWidth < 1100
      ? window.scrollY : (list.current?.scrollTop ?? 0);
    setNotice("");
    setFocusHeading(fromInspector);
    if (id && window.innerWidth < 1100 && window.scrollY) window.scrollTo(0, 0);
    history.pushState(null, "", location.pathname + location.search + (id ? `#crew=${id}` : ""));
    setSelected(id);
  }

  const result = crews.filter(crew => matchesStatus(crew, filter) && matchesFilter(crew, search.toLowerCase()));
  const groups = orderFleet(result, sort);
  const crewCount = `${crews.length} ${crews.length === 1 ? "crew" : "crews"}`;
  const active = crews.find(crew => crew.crew_id === selected);
  const fleetGroups = [
    { label: "Active", crews: groups.running, showStatus: false },
    { label: "Asleep", crews: groups.inactive.filter(crew => crew.status === "stopped"), showStatus: false },
    { label: "Other", crews: groups.inactive.filter(crew => crew.status !== "stopped"), showStatus: true },
  ].filter(group => group.crews.length > 0);
  const ordered = fleetGroups.flatMap(group => group.crews);
  const showsWarning = (crew: Crew) => crew.status === "running" && showsGatewayWarning(crew);
  const hasSignals = (crew: Crew, showStatus: boolean) => showStatus || !!crew.captain || showsWarning(crew);
  const showSignalsColumn = fleetGroups.some(group => group.crews.some(crew => hasSignals(crew, group.showStatus)));
  const position = ordered.findIndex(crew => crew.crew_id === selected);
  const navigation = {
    position,
    total: ordered.length,
    previous: position > 0 ? ordered[position - 1] : undefined,
    next: position >= 0 ? ordered[position + 1] : undefined,
    select: (id: string) => select(id, true),
  };
  const toggleCrew = (crew: Crew) => select(selected === crew.crew_id ? null : crew.crew_id);
  const expandProps = (crew: Crew) => ({
    id: `inspect-${crew.crew_id}`,
    "aria-expanded": selected === crew.crew_id,
    "aria-controls": selected === crew.crew_id ? `details-${crew.crew_id}` : undefined,
    "aria-label": `${selected === crew.crew_id ? "Collapse" : "Expand"} details for ${crew.crew_id}`,
  });
  const signals = (crew: Crew, showStatus: boolean) => <>
    {showStatus && <StatusBadge status={crew.status} />}<CaptainBadge captain={crew.captain} />
    {showsWarning(crew) &&
      <span className="radar-warning"><TriangleAlert aria-hidden="true" size={15} />Gateway unreachable</span>}
  </>;
  const actions = (crew: Crew) => <div className="radar-controls">
    <Dashboard crew={crew} /><CopyButton crewId={crew.crew_id} />
  </div>;

  return (
    <main className="radar-shell">
      <header className="radar-header">
        <h1><Radar size={22} aria-hidden="true" />Ghostship Radar</h1>
        {fleet.data && <FleetSummary data={fleet.data} />}
        <StatusBar fleet={fleet} />
        <LogoutControl />
        <MailActivityFreshness activity={mailActivity} />
      </header>
      {notice && <p className="radar-notice" role="status">{notice}</p>}
      <div className={active ? "radar-workspace has-crew" : "radar-workspace"}>
        <section className="radar-fleet" aria-labelledby="radar-fleet-title">
          <div className="fleet-toolbar">
            <div className="radar-controls radar-title">
              <div className="fleet-title">
                <h2 id="radar-fleet-title">Fleet</h2>
                {fleet.data && <span className="fleet-result-count">
                  {result.length === crews.length ? crewCount : `${result.length} of ${crewCount}`}
                </span>}
              </div>
              <div className="radar-controls segmented-control fleet-layout" role="group" aria-label="Fleet layout">
                {(["List", "Cards"] as const).map(name => <button type="button" key={name} aria-pressed={mode === name}
                  aria-label={name} title={`${name} view`} onClick={() => setMode(name)}>
                  {name === "List" ? <LayoutList aria-hidden="true" size={18} /> : <LayoutGrid aria-hidden="true" size={18} />}
                </button>)}
              </div>
            </div>
            <div className="radar-controls radar-search">
              <div className="fleet-search-field">
                <FleetFilter value={search} onChange={setSearch} />
              </div>
              <label>
                <span className="visually-hidden">Sort</span>
                <select value={sort ?? ""} onChange={event => {
                  const order = event.target.value;
                  setSort(order === "asc" || order === "desc" ? order : null);
                }}>
                  <option value="">Newest created</option>
                  <option value="desc">Last task: newest</option>
                  <option value="asc">Last task: oldest</option>
                </select>
              </label>
            </div>
            <div className="radar-controls radar-filters" role="group" aria-label="Crew status filter">
              {filters.map(name => <button key={name} type="button" aria-pressed={name === filter} onClick={() => setFilter(name)}>
                {name === "Needs attention" && <TriangleAlert size={14} aria-hidden="true" />}{name}
              </button>)}
            </div>
          </div>
          <div className="fleet-results" ref={list}>
            {!fleet.data ? <p className="fleet-empty">{fleet.error ? "Could not load the fleet." : "Fetching fleet data…"}</p>
              : !crews.length ? <p className="fleet-empty">No crews registered.</p>
              : !result.length ? <div className="fleet-empty">
                <p>No crews match filter.</p>
                <button type="button" className="radar-action" onClick={() => {
                  setSearch("");
                  setFilter("All");
                  document.getElementById("fleet-filter")?.focus();
                }}>Clear filters</button>
              </div> : null}
            {mode === "Cards" ? fleetGroups.map(group => (
              <section key={group.label} className="radar-group">
                <h3>{group.label} <span>{group.crews.length}</span></h3>
                <ul className="radar-cards">
                  {group.crews.map(crew => <li key={crew.crew_id} className={crew.crew_id === selected ? "selected" : ""}>
                    <button {...expandProps(crew)} type="button" className="crew-card-select" onClick={() => toggleCrew(crew)}>
                      <span className="crew-card-heading"><span className="crew-id">{crew.crew_id}</span><ChevronRight aria-hidden="true" size={16} /></span>
                      {hasSignals(crew, group.showStatus) && <span className="crew-card-state">
                        {signals(crew, group.showStatus)}
                      </span>}
                      <span>{crewComp(crew)} · {crew.acp_backend || "kiro"}</span>
                      <MailActivityDisplay activity={mailActivityByCrew.get(crew.crew_id)}
                        loading={!mailActivity.data && mailActivity.pending} />
                      <span>Last task <Timestamp iso={crew.last_task_at} /></span>
                    </button>
                    <div className="crew-card-actions">{actions(crew)}</div>
                  </li>)}
                </ul>
              </section>
            )) : !!result.length && <table className="radar-list" aria-label="Fleet crews">
              <thead><tr>
                <th scope="col">Crew</th>
                {showSignalsColumn && <th scope="col">Status</th>}
                <th scope="col" className="fleet-mail-col">Sent mail</th>
                <th scope="col" className="fleet-time-col" aria-sort={sort === "desc" ? "descending" : sort === "asc" ? "ascending" : "none"}>
                  Last task
                </th>
                <th scope="col" className="fleet-actions-col">Actions</th>
              </tr></thead>
              {fleetGroups.map(group => <tbody key={group.label} aria-labelledby={`fleet-group-${group.label}`}>
                <tr className="fleet-group-row"><td colSpan={showSignalsColumn ? 5 : 4}>
                  <h3 id={`fleet-group-${group.label}`}>{group.label} <span>{group.crews.length}</span></h3>
                </td></tr>
                {group.crews.map(crew => {
                  return <tr key={crew.crew_id} data-crew-id={crew.crew_id}
                    className={crew.crew_id === selected ? "data-row selected" : "data-row"}
                    onClick={() => { if (!window.getSelection()?.toString()) toggleCrew(crew); }}>
                    <td>
                      <button {...expandProps(crew)} type="button" className="radar-crew-name expand-btn"
                        onClick={event => { event.stopPropagation(); toggleCrew(crew); }}>
                        <span className="crew-id">{crew.crew_id}</span><ChevronRight aria-hidden="true" size={14} />
                      </button>
                      <small>{crewComp(crew)} · {crew.acp_backend || "kiro"}
                        {crew.last_task_at && <span className="compact-last-task"> · Last task <Timestamp iso={crew.last_task_at} /></span>}
                      </small>
                    </td>
                    {showSignalsColumn && <td data-label="Status"><div className="crew-state">{signals(crew, group.showStatus)}</div></td>}
                    <td className="fleet-mail-col" data-label="Sent mail">
                      <MailActivityDisplay activity={mailActivityByCrew.get(crew.crew_id)}
                        loading={!mailActivity.data && mailActivity.pending} />
                    </td>
                    <td className="fleet-time-col" data-label="Last task"><Timestamp iso={crew.last_task_at} /></td>
                    <td className="fleet-actions-col">{actions(crew)}</td>
                  </tr>;
                })}
              </tbody>)}
            </table>}
          </div>
        </section>
        {crews.map(crew => <CrewInspector key={crew.crew_id} crew={crew} open={crew.crew_id === selected}
          fleetUpdatedAt={fleet.lastSuccessAt} outside={!result.includes(crew)} close={() => select(null)}
          view={view} setView={setView} navigation={navigation} focusHeading={focusHeading} />)}
      </div>
    </main>
  );
}
