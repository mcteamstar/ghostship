import { act, fireEvent, render, screen } from "@testing-library/react";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../../src/App";
import { crew, fleet, jsonResponse, mailActivity, routeFetch } from "../support/fixtures";

const activity = (retained: number, bucketCounts: Array<[number, number]> = []) => {
  const buckets = Array(60).fill(0) as number[];
  for (const [index, count] of bucketCounts) buckets[index] = count;
  return mailActivity([{ crew_id: "alpha", available: true, retained_total: retained, buckets }]);
};

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("fleet mail activity", () => {
  it("shows zero as the retained mail total", async () => {
    routeFetch({
      "/api/crews": () => jsonResponse(fleet([crew()])),
      "/api/crews/mail-activity": () => jsonResponse(activity(0)),
    });
    render(<App />);

    expect(await screen.findByLabelText("Mail 0")).toBeInTheDocument();
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });

  it("shows only the retained mail total in List and Cards", async () => {
    const buckets: Array<[number, number]> = [[10, 2], [59, 1]];
    routeFetch({
      "/api/crews": () => jsonResponse(fleet([crew()])),
      "/api/crews/mail-activity": () => jsonResponse(activity(8, buckets)),
    });
    render(<App />);

    expect(await screen.findByLabelText("Mail 8")).toBeInTheDocument();
    expect(screen.queryByText(/last hour/)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Cards" }));
    expect(screen.getByLabelText("Mail 8").parentElement).toHaveTextContent("Mail 8");
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });

  it("shows unavailable instead of zero for a crew whose activity could not be read", async () => {
    routeFetch({
      "/api/crews": () => jsonResponse(fleet([crew()])),
      "/api/crews/mail-activity": () => jsonResponse(mailActivity([
        { crew_id: "alpha", available: false },
      ])),
    });
    render(<App />);

    expect(await screen.findByLabelText("Mail count unavailable")).toHaveTextContent("—");
    expect(screen.queryByText(/Retained 0/)).not.toBeInTheDocument();
  });

  it("keeps the last total through a failed refresh without extra status copy", async () => {
    vi.useFakeTimers();
    let fail = false;
    routeFetch({
      "/api/crews": () => jsonResponse(fleet([crew()])),
      "/api/crews/mail-activity": () => fail
        ? jsonResponse({ error: "unavailable" }, 502)
        : jsonResponse(activity(4, [[59, 1]])),
    });
    render(<App />);

    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    expect(screen.getByLabelText("Mail 4")).toBeInTheDocument();
    expect(screen.queryByText(/mail activity refreshed|refresh mail activity/i)).not.toBeInTheDocument();

    fail = true;
    await act(async () => { await vi.advanceTimersByTimeAsync(60_000); });
    expect(screen.getByLabelText("Mail 4")).toBeInTheDocument();

    fail = false;
    await act(async () => { await vi.advanceTimersByTimeAsync(60_000); });
    expect(screen.getByLabelText("Mail 4")).toBeInTheDocument();
  });

  it("keeps the activity column readable in the 360 px stacked list rules", async () => {
    Object.defineProperty(window, "innerWidth", { configurable: true, value: 360 });
    const css = readFileSync(resolve("src/styles/radar.css"), "utf-8");
    routeFetch({
      "/api/crews": () => jsonResponse(fleet([crew()])),
      "/api/crews/mail-activity": () => jsonResponse(activity(1, [[59, 1]])),
    });
    const { container } = render(<App />);

    expect(await screen.findByLabelText("Mail 1")).toBeInTheDocument();
    expect(container.querySelector(".mail-activity-sparkline")).not.toBeInTheDocument();
    expect(css).toContain(".radar-list .data-row .fleet-mail-col { grid-column: 1 / -1; }");
    expect(css).toContain(".mail-activity-count");
  });
});
