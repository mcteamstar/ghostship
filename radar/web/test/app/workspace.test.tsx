import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "../../src/App";
import { MAILBOX_ORDER } from "../../src/api/types";
import { crew, fleet, jsonResponse, routeFetch } from "../support/fixtures";

afterEach(() => {
  history.replaceState(null, "", location.pathname);
  vi.unstubAllGlobals();
});
it("preserves fleet filters and inspection across presentation modes", async () => {
  routeFetch({
    "/api/crews": () => jsonResponse(fleet([
      crew({ crew_id: "alpha", gateway_healthy: false }),
      crew({ crew_id: "beta", status: "stopped", gateway_healthy: false }),
    ])),
    "/api/crews/alpha/agents": () => jsonResponse({ agents: [] }),
  });
  render(<App />);
  await screen.findByRole("button", { name: "Expand details for alpha" });
  fireEvent.click(screen.getByRole("button", { name: "Needs attention" }));
  fireEvent.change(screen.getByRole("textbox", { name: "Filter crews" }), { target: { value: "alpha" } });
  fireEvent.click(screen.getByRole("button", { name: "Expand details for alpha" }));
  fireEvent.click(screen.getByRole("button", { name: "Cards" }));
  expect(screen.getByRole("textbox", { name: "Filter crews" })).toHaveValue("alpha");
  expect(screen.getByRole("button", { name: "Needs attention" })).toHaveAttribute("aria-pressed", "true");
  expect(screen.getByRole("heading", { name: "Ghostship Radar", level: 1 })).toBeVisible();
  expect(screen.queryByRole("navigation", { name: "Radar" })).toBeNull();
  const inspector = screen.getByRole("complementary", { name: "Crew details" });
  expect(within(inspector).getByRole("heading", { name: "alpha", level: 2 })).toBeVisible();
  expect(within(inspector).getByRole("region", { name: "Messages" })).toBeVisible();
  expect(within(inspector).getByRole("button", { name: "Messages", pressed: true })).toBeVisible();
  expect(within(inspector).queryByRole("region", { name: "Crew overview" })).toBeNull();
  fireEvent.click(within(inspector).getByRole("button", { name: "Overview" }));
  expect(within(inspector).getByRole("region", { name: "Crew overview" })).toBeVisible();
  expect(within(inspector).queryByRole("region", { name: "Messages" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Expand details for beta" })).toBeNull();
});

it("groups the same retained deliveries by time, sender and recipient", async () => {
  const mailboxes = Object.fromEntries(MAILBOX_ORDER.map(name => [name, name === "ghost" ? [
    { subject: "Older handoff", sender: null, timestamp: null },
    { subject: "Review ready", sender: "raven", timestamp: "2026-11-28T03:00:00Z" },
  ] : []]));
  routeFetch({
    "/api/crews": () => jsonResponse(fleet([crew({ crew_id: "alpha", status: "stopped" })])),
    "/api/crews/alpha/mail-history": () => jsonResponse({ mailboxes, capped: true }),
  });
  render(<App />);
  await screen.findByRole("button", { name: "Expand details for alpha" });
  fireEvent.click(screen.getByRole("button", { name: "Expand details for alpha" }));
  const history = await screen.findByRole("region", { name: "Mailbox history" });
  expect(within(history).getAllByRole("listitem")[0]).toHaveTextContent("Review ready");
  fireEvent.click(within(history).getByRole("button", { name: "Sender" }));
  expect(within(history).getByRole("heading", { name: /unknown sender/i })).toBeVisible();
  fireEvent.click(within(history).getByRole("button", { name: "Recipient" }));
  expect(within(history).getByRole("heading", { name: /ghost.*2/i })).toBeVisible();
  expect(within(history).getByText(/up to 50/)).toBeVisible();
});

it("loads mail when a crew is selected, retries failure, and retains the snapshot", async () => {
  const mailboxes = Object.fromEntries(MAILBOX_ORDER.map(name => [name, []]));
  const historyRead = vi.fn()
    .mockImplementationOnce(() => jsonResponse({}, 502))
    .mockImplementation(() => jsonResponse({ mailboxes, capped: false }));
  routeFetch({
    "/api/crews": () => jsonResponse(fleet([crew({ crew_id: "alpha", status: "stopped" })])),
    "/api/crews/alpha/mail-history": historyRead,
  });
  render(<App />);
  expect(historyRead).not.toHaveBeenCalled();
  fireEvent.click(await screen.findByRole("button", { name: "Expand details for alpha" }));
  fireEvent.click(await screen.findByRole("button", { name: "Retry mailbox history" }));
  fireEvent.click(await screen.findByRole("button", { name: "Recipient" }));
  expect(screen.getByRole("button", { name: "Recipient" })).toHaveAttribute("aria-pressed", "true");
  expect(historyRead).toHaveBeenCalledTimes(2);
});

it("opens cards from their metadata and keeps card actions independent", async () => {
  routeFetch({
    "/api/crews": () => jsonResponse(fleet([
      crew({ crew_id: "alpha", status: "stopped", dashboard_url: "http://localhost:8443/" }),
    ])),
  });
  render(<App />);
  await screen.findByRole("button", { name: "Expand details for alpha" });
  fireEvent.click(screen.getByRole("button", { name: "Cards" }));
  const card = screen.getByRole("listitem");
  const dashboard = within(card).getByRole("link", { name: "Wake and open dashboard" });
  expect(dashboard).toHaveAttribute("href", "http://localhost:8443/");
  dashboard.addEventListener("click", event => event.preventDefault(), { once: true });
  fireEvent.click(dashboard);
  fireEvent.click(within(card).getByRole("button", { name: "Copy crew ID alpha" }));
  expect(screen.queryByRole("complementary", { name: "Crew details" })).toBeNull();

  fireEvent.click(within(card).getByText("spec-ops · kiro"));
  expect(screen.getByRole("complementary", { name: "Crew details" })).toBeVisible();
  expect(within(card).getByRole("button", { name: "Collapse details for alpha" })).toHaveAttribute("aria-expanded", "true");
});

it("filters retained deliveries by subject, sender, and receiving mailbox", async () => {
  const deliveries = {
    ghost: [
      { subject: "Review ready", sender: "raven", timestamp: null },
      { subject: "Patch landed", sender: "wraith", timestamp: null },
    ],
    admiral: [{ subject: "Review follow-up", sender: "raven", timestamp: null }],
  };
  routeFetch({
    "/api/crews": () => jsonResponse(fleet([crew({ crew_id: "alpha", status: "stopped" })])),
    "/api/crews/alpha/mail-history": () => jsonResponse({ mailboxes: { ...Object.fromEntries(MAILBOX_ORDER.map(name => [name, []])), ...deliveries }, capped: false }),
  });
  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: "Expand details for alpha" }));
  const history = within(await screen.findByRole("region", { name: "Mailbox history" }));
  const search = history.getByRole("searchbox", { name: "Search retained messages" });
  fireEvent.change(search, { target: { value: "review" } });
  expect(history.getAllByRole("listitem")).toHaveLength(2);
  fireEvent.change(search, { target: { value: "raven" } });
  expect(history.getAllByRole("listitem")).toHaveLength(2);
  fireEvent.change(history.getByRole("combobox", { name: "Receiving mailbox" }), { target: { value: "ghost" } });
  expect(history.getByRole("listitem")).toHaveTextContent("Review ready");
  fireEvent.change(search, { target: { value: "admiral" } });
  expect(history.getByText("No matching deliveries.")).toBeVisible();
  fireEvent.click(history.getByRole("button", { name: "Clear search" }));
  expect(history.getAllByRole("listitem")).toHaveLength(2);
});

it("shows only overdue captains and unhealthy running crews under Needs attention", async () => {
  const checkin = (minutes: number) => new Date(Date.now() - minutes * 60_000).toISOString();
  routeFetch({
    "/api/crews": () => jsonResponse(fleet([
      crew({ crew_id: "fresh", captain: { enabled: true, schedule: "every 300s", last_checkin_at: checkin(1) } }),
      crew({ crew_id: "overdue", captain: { enabled: true, schedule: "every 300s", last_checkin_at: checkin(20) } }),
      crew({ crew_id: "paused", captain: { enabled: false, schedule: "every 300s", last_checkin_at: checkin(60) } }),
      crew({ crew_id: "stopped", status: "stopped", gateway_healthy: false }),
      crew({ crew_id: "unhealthy", gateway_healthy: false }),
    ])),
  });
  render(<App />);
  await screen.findByRole("button", { name: "Expand details for fresh" });
  fireEvent.click(screen.getByRole("button", { name: "Needs attention" }));
  expect(screen.getAllByRole("button", { name: /Expand details for / }).map(
    button => button.getAttribute("aria-label"),
  ).sort()).toEqual(["Expand details for overdue", "Expand details for unhealthy"]);
});

it("navigates within the filtered crew list and follows browser history", async () => {
  routeFetch({
    "/api/crews": () => jsonResponse(fleet([
      crew({ crew_id: "alpha" }),
      crew({ crew_id: "alpine" }),
      crew({ crew_id: "beta" }),
    ])),
  });
  render(<App />);
  await screen.findByRole("button", { name: "Expand details for alpha" });
  fireEvent.change(screen.getByRole("textbox", { name: "Filter crews" }), { target: { value: "al" } });
  fireEvent.click(screen.getByRole("button", { name: "Expand details for alpha" }));
  expect(screen.getByRole("button", { name: "Previous crew" })).toBeDisabled();
  fireEvent.click(screen.getByRole("button", { name: "Next crew" }));
  expect(screen.getByRole("heading", { name: "alpine" })).toBeVisible();
  expect(screen.getByRole("button", { name: "Next crew" })).toBeDisabled();

  history.back();
  expect(await screen.findByRole("heading", { name: "alpha" })).toBeVisible();
  history.forward();
  expect(await screen.findByRole("heading", { name: "alpine" })).toBeVisible();
});

it("clears the inspector when polling removes the selected crew", async () => {
  let current = [crew({ crew_id: "alpha" })];
  routeFetch({ "/api/crews": () => jsonResponse(fleet(current)) });
  vi.useFakeTimers();
  try {
    render(<App />);
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    fireEvent.click(screen.getByRole("button", { name: "Expand details for alpha" }));
    expect(screen.getByRole("complementary", { name: "Crew details" })).toBeVisible();
    current = [];
    await act(async () => { await vi.advanceTimersByTimeAsync(25_001); });
    expect(screen.queryByRole("complementary", { name: "Crew details" })).toBeNull();
    expect(screen.getByText("The selected crew is no longer in the fleet.")).toBeVisible();
    expect(location.hash).toBe("");
  } finally {
    vi.useRealTimers();
  }
});
