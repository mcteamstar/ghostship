import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { REMEMBERED_API_KEY_STORAGE_KEY } from "../../src/auth/rememberedKey";
import { LogoutControl } from "../../src/components/LogoutControl";

afterEach(() => {
  window.localStorage.clear();
  document.cookie = "gs_csrf=; Max-Age=0; path=/";
  vi.unstubAllGlobals();
});

describe("Radar Logout control", () => {
  it("clears the local key, submits the CSRF token, and returns to login on success", async () => {
    window.localStorage.setItem(REMEMBERED_API_KEY_STORAGE_KEY, "installation-key");
    document.cookie = "gs_csrf=csrf-token; path=/";
    const navigate = vi.fn();
    const fetchMock = vi.fn(async (_url: string, init: RequestInit) => {
      expect(window.localStorage.getItem(REMEMBERED_API_KEY_STORAGE_KEY)).toBeNull();
      expect((init.body as FormData).get("csrf_token")).toBe("csrf-token");
      return new Response("OK", { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<LogoutControl navigate={navigate} />);
    fireEvent.click(screen.getByRole("button", { name: "Logout" }));
    await waitFor(() => expect(navigate).toHaveBeenCalledWith("/dashboard/login"));

    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock).toHaveBeenCalledWith("/dashboard/logout", expect.objectContaining({
      method: "POST",
      credentials: "include",
    }));
    const init = fetchMock.mock.calls[0]?.[1] as RequestInit;
    expect(init.body).toBeInstanceOf(FormData);
    expect((init.body as FormData).get("csrf_token")).toBe("csrf-token");
  });

  it("reports unconfirmed revocation and allows a successful retry", async () => {
    window.localStorage.setItem(REMEMBERED_API_KEY_STORAGE_KEY, "installation-key");
    const navigate = vi.fn();
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(new Response("Unavailable", { status: 503 }))
      .mockResolvedValueOnce(new Response("OK", { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    render(<LogoutControl navigate={navigate} />);
    fireEvent.click(screen.getByRole("button", { name: "Logout" }));
    expect(await screen.findByText(/Session revocation may not have completed/)).toBeInTheDocument();
    expect(window.localStorage.getItem(REMEMBERED_API_KEY_STORAGE_KEY)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Retry logout" }));

    await waitFor(() => expect(navigate).toHaveBeenCalledWith("/dashboard/login"));
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("does not offer logout on a keyless install", () => {
    render(<LogoutControl navigate={vi.fn()} />);
    expect(screen.queryByRole("button", { name: "Logout" })).toBeNull();
  });
});
