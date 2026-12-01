import { act, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../../src/App";
import { SESSION_EXPIRED_EVENT, REMEMBERED_API_KEY_STORAGE_KEY } from "../../src/auth/rememberedKey";
import { callsTo, crew, fleet, htmlResponse, jsonResponse, routeFetch } from "../support/fixtures";

afterEach(() => {
  window.localStorage.clear();
  window.history.replaceState(null, "", "/");
  vi.unstubAllGlobals();
});

describe("remembered session recovery in Radar", () => {
  it("redirects an expired protected request once and sends no API key with Radar requests", async () => {
    window.localStorage.setItem(REMEMBERED_API_KEY_STORAGE_KEY, "installation-key");
    window.history.replaceState(null, "", "/crews?filter=active#crew=alpha");
    const fetchMock = routeFetch({
      "/api/crews": () => htmlResponse("<html>Login</html>"),
    });
    const navigate = vi.fn();
    render(<App navigate={navigate} />);

    await waitFor(() => expect(navigate).toHaveBeenCalledTimes(1));
    const redirect = new URL(navigate.mock.calls[0]?.[0] ?? "", window.location.origin);
    expect(redirect.pathname).toBe("/dashboard/login");
    expect(redirect.searchParams.get("next")).toBe("/crews?filter=active#crew=alpha");

    const [request] = callsTo(fetchMock, "/api/crews");
    expect(request?.credentials).toBe("include");
    expect(request?.redirect).toBe("manual");
    expect(request).not.toHaveProperty("headers");

    act(() => {
      window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT));
      window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT));
    });
    expect(navigate).toHaveBeenCalledTimes(1);
  });

  it("keeps the sign-in link and open-access UI when no key is saved", async () => {
    const fetchMock = routeFetch({
      "/api/crews": () => jsonResponse(fleet([crew({ crew_id: "alpha" })])),
    });
    const navigate = vi.fn();
    render(<App navigate={navigate} />);
    await screen.findByText(/Refreshed at:/);

    expect(screen.queryByRole("button", { name: "Logout" })).toBeNull();
    expect(navigate).not.toHaveBeenCalled();
    expect(callsTo(fetchMock, "/api/crews")).toHaveLength(1);
  });

  it("keeps the existing sign-in message and link on expiry without a saved key", async () => {
    const navigate = vi.fn();
    routeFetch({ "/api/crews": () => htmlResponse("<html>Login</html>") });
    render(<App navigate={navigate} />);

    expect(await screen.findByText("Session expired, sign in again")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/dashboard/login");
    expect(navigate).not.toHaveBeenCalled();
  });
});
