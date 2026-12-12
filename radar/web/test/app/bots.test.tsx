import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../src/App";
import { crew, fleet, jsonResponse, routeFetch } from "../support/fixtures";

const ROW = 'tr[data-crew-id="alpha"]';

const RUNNING_CREW = crew({
  crew_id: "alpha",
  status: "running",
  dashboard_url: "http://localhost:64059",
});

const BOT_ROSTER = {
  bots: [
    { role: "banshee", slug: "banshee-abc123", enrollment: "verified" },
  ],
  inventory_known: true,
  crew_instance: "2026-12-07T10:00:00Z",
  dashboard_port: 64059,
};

const REPORTS_RESPONSE = {
  reports: [
    {
      report_id: "r1",
      verdict: "APPROVED",
      created_at: "2026-12-07T11:00:00.000Z",
      type: "review",
      dashboard_url: "http://localhost:64059/bots/banshee",
    },
  ],
  supported: true,
  has_more: false,
};

/** Opens the alpha crew detail on the Overview tab. */
async function openOverview(extraRoutes: Record<string, () => Response> = {}): Promise<void> {
  routeFetch({
    "/api/crews": () => jsonResponse(fleet([RUNNING_CREW])),
    "/api/crews/alpha/bots": () => jsonResponse(BOT_ROSTER),
    ...extraRoutes,
  });
  render(<App />);
  await screen.findByText(/Refreshed at:/);
  fireEvent.click(document.querySelector(ROW) as HTMLElement);
  fireEvent.click(screen.getByRole("button", { name: "Overview" }));
}

afterEach(() => {
  vi.unstubAllGlobals();
  window.location.hash = "";
});

describe("BotsSection — roster", () => {
  it("shows a verified bot row with an Open button", async () => {
    await openOverview();
    await waitFor(() => expect(screen.getByText("banshee")).toBeInTheDocument());
    expect(screen.getByRole("button", { name: "Open banshee" })).toBeInTheDocument();
  });

  it("shows the Reports disclosure for a verified bot with a slug", async () => {
    await openOverview();
    await waitFor(() => expect(screen.getByText("banshee")).toBeInTheDocument());
    expect(screen.getByText("Reports")).toBeInTheDocument();
  });
});

describe("BotsSection — reports (TRN-413)", () => {
  it("fetches and renders report metadata when the disclosure is opened", async () => {
    await openOverview({
      "/api/crews/alpha/bots/banshee/reports": () => jsonResponse(REPORTS_RESPONSE),
    });
    await waitFor(() => expect(screen.getByText("Reports")).toBeInTheDocument());
    fireEvent.click(screen.getByText("Reports"));
    await waitFor(() => expect(screen.getByText("APPROVED")).toBeInTheDocument());
    expect(screen.getByRole("link", { name: "View in dashboard" })).toHaveAttribute(
      "href",
      "http://localhost:64059/bots/banshee",
    );
  });

  it("shows unsupported message when gateway lacks report support", async () => {
    await openOverview({
      "/api/crews/alpha/bots/banshee/reports": () =>
        jsonResponse({ reports: [], supported: false, has_more: false }),
    });
    await waitFor(() => expect(screen.getByText("Reports")).toBeInTheDocument());
    fireEvent.click(screen.getByText("Reports"));
    await waitFor(() =>
      expect(screen.getByText(/not supported by this gateway/i)).toBeInTheDocument(),
    );
  });

  it("shows denied message when grant is absent or revoked", async () => {
    await openOverview({
      "/api/crews/alpha/bots/banshee/reports": () =>
        jsonResponse({ reports: [], supported: true, denied: true, has_more: false }),
    });
    await waitFor(() => expect(screen.getByText("Reports")).toBeInTheDocument());
    fireEvent.click(screen.getByText("Reports"));
    await waitFor(() =>
      expect(screen.getByText(/access denied or unavailable/i)).toBeInTheDocument(),
    );
  });

  it("shows empty state when no reports have been published", async () => {
    await openOverview({
      "/api/crews/alpha/bots/banshee/reports": () =>
        jsonResponse({ reports: [], supported: true, has_more: false }),
    });
    await waitFor(() => expect(screen.getByText("Reports")).toBeInTheDocument());
    fireEvent.click(screen.getByText("Reports"));
    await waitFor(() =>
      expect(screen.getByText(/no reports published/i)).toBeInTheDocument(),
    );
  });

  it("shows a 'more in dashboard' note when has_more is true", async () => {
    const many = { ...REPORTS_RESPONSE, has_more: true };
    await openOverview({
      "/api/crews/alpha/bots/banshee/reports": () => jsonResponse(many),
    });
    await waitFor(() => expect(screen.getByText("Reports")).toBeInTheDocument());
    fireEvent.click(screen.getByText("Reports"));
    await waitFor(() =>
      expect(screen.getByText(/more reports available in the dashboard/i)).toBeInTheDocument(),
    );
  });

  it("shows an error state when the reports fetch fails", async () => {
    await openOverview({
      "/api/crews/alpha/bots/banshee/reports": () =>
        new Response("{}", { status: 503, headers: { "content-type": "application/json" } }),
    });
    await waitFor(() => expect(screen.getByText("Reports")).toBeInTheDocument());
    fireEvent.click(screen.getByText("Reports"));
    await waitFor(() =>
      expect(screen.getByText(/could not fetch reports/i)).toBeInTheDocument(),
    );
  });
});

describe("BotsSection — openBot (TRN-424)", () => {
  let assign: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    // jsdom's Location methods are non-configurable, so the whole location is
    // replaced; the file-level afterEach restores it via vi.unstubAllGlobals().
    assign = vi.fn();
    vi.stubGlobal("location", { hash: "", search: "", pathname: "/", assign });
  });

  it("navigates to the dashboard URL built from crew_id and the bot slug", async () => {
    await openOverview();
    await waitFor(() => expect(screen.getByRole("button", { name: "Open banshee" })).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: "Open banshee" }));
    await waitFor(() => expect(assign).toHaveBeenCalledTimes(1));
    const url = new URL(String(assign.mock.calls[0][0]));
    expect(url.origin).toBe("http://localhost:64059");
    expect(url.pathname).toBe("/members");
    expect(url.searchParams.get("member")).toBe("banshee-abc123");
    expect(url.searchParams.get("gs_bot_crew")).toBe("alpha");
    expect(url.searchParams.get("gs_bot_instance")).toBe("2026-12-07T10:00:00Z");
    expect(url.searchParams.get("gs_bot_port")).toBe("64059");
  });

  it("shows the stale-roster notice when the bot is gone at click time", async () => {
    let botsCalls = 0;
    await openOverview({
      "/api/crews/alpha/bots": () => {
        botsCalls += 1;
        // The re-read inside openBot sees a fleet where the bot no longer exists.
        return botsCalls === 1 ? jsonResponse(BOT_ROSTER)
          : jsonResponse({ ...BOT_ROSTER, bots: [] });
      },
    });
    await waitFor(() => expect(screen.getByRole("button", { name: "Open banshee" })).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: "Open banshee" }));
    await waitFor(() =>
      expect(screen.getByText(/Crew dashboard changed/i)).toBeInTheDocument(),
    );
    expect(assign).not.toHaveBeenCalled();
  });

  it("shows an error notice when the re-read fetch fails", async () => {
    let botsCalls = 0;
    await openOverview({
      "/api/crews/alpha/bots": () => {
        botsCalls += 1;
        return botsCalls === 1 ? jsonResponse(BOT_ROSTER)
          : new Response("{}", { status: 503, headers: { "content-type": "application/json" } });
      },
    });
    await waitFor(() => expect(screen.getByRole("button", { name: "Open banshee" })).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: "Open banshee" }));
    await waitFor(() =>
      expect(screen.getByText(/Could not open this Bot/i)).toBeInTheDocument(),
    );
    expect(assign).not.toHaveBeenCalled();
  });

  it("launches a single navigation when Open is clicked twice rapidly", async () => {
    await openOverview();
    await waitFor(() => expect(screen.getByRole("button", { name: "Open banshee" })).toBeInTheDocument());
    const button = screen.getByRole("button", { name: "Open banshee" });
    fireEvent.click(button);
    fireEvent.click(button);
    await waitFor(() => expect(screen.getByText("banshee")).toBeInTheDocument());
    expect(assign).toHaveBeenCalledTimes(1);
  });
});
