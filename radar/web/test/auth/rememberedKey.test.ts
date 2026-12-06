import { afterEach, describe, expect, it, vi } from "vitest";
import {
  loginUrlForLocation,
  readRememberedApiKey,
  redirectToLoginForRememberedKey,
  REMEMBERED_API_KEY_STORAGE_KEY,
} from "../../src/auth/rememberedKey";

afterEach(() => {
  window.localStorage.clear();
});

describe("remembered-key session recovery", () => {
  it("preserves the current path, query, and fragment in a same-origin login URL", () => {
    const url = loginUrlForLocation({
      pathname: "/crews",
      search: "?filter=active&sort=last",
      hash: "#crew=alpha",
    });
    const parsed = new URL(url, window.location.origin);
    expect(parsed.origin).toBe(window.location.origin);
    expect(parsed.pathname).toBe("/dashboard/login");
    expect(parsed.searchParams.get("next")).toBe("/crews?filter=active&sort=last#crew=alpha");
  });

  it("redirects only when a key exists and does not redirect from the login page", () => {
    const navigate = vi.fn();
    const location = { pathname: "/crews", search: "?view=cards", hash: "#crew=alpha" };
    expect(redirectToLoginForRememberedKey(location, navigate)).toBe(false);
    expect(navigate).not.toHaveBeenCalled();

    window.localStorage.setItem(REMEMBERED_API_KEY_STORAGE_KEY, "installation-key");
    expect(redirectToLoginForRememberedKey(location, navigate)).toBe(true);
    expect(navigate).toHaveBeenCalledWith("/dashboard/login?next=%2Fcrews%3Fview%3Dcards%23crew%3Dalpha");
    expect(navigate.mock.calls[0]?.[0]).not.toContain("installation-key");

    navigate.mockClear();
    expect(redirectToLoginForRememberedKey({ pathname: "/dashboard/login", search: "", hash: "" }, navigate)).toBe(false);
    expect(navigate).not.toHaveBeenCalled();
  });

  it("treats unavailable local storage as no remembered key", () => {
    const original = window.localStorage;
    Object.defineProperty(window, "localStorage", {
      configurable: true,
      value: { getItem: () => { throw new DOMException("blocked", "SecurityError"); } },
    });
    try {
      expect(readRememberedApiKey()).toBeNull();
      expect(redirectToLoginForRememberedKey(
        { pathname: "/crews", search: "", hash: "" },
        vi.fn(),
      )).toBe(false);
    } finally {
      Object.defineProperty(window, "localStorage", { configurable: true, value: original });
    }
  });
});
