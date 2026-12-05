export const REMEMBERED_API_KEY_STORAGE_KEY = "gs_api_key";
export const SESSION_EXPIRED_EVENT = "radar:session-expired";

export type CurrentLocation = Pick<Location, "pathname" | "search" | "hash">;

/** Returns the key saved for this origin, or null when storage is unavailable. */
export function readRememberedApiKey(): string | null {
  try {
    return window.localStorage.getItem(REMEMBERED_API_KEY_STORAGE_KEY);
  } catch {
    return null;
  }
}

/** Removes the key for this origin. Returns false when browser storage is blocked. */
export function clearRememberedApiKey(): boolean {
  try {
    window.localStorage.removeItem(REMEMBERED_API_KEY_STORAGE_KEY);
    return true;
  } catch {
    return false;
  }
}

export function loginUrlForLocation(location: CurrentLocation): string {
  const next = `${location.pathname}${location.search}${location.hash}`;
  return `/dashboard/login?${new URLSearchParams({ next }).toString()}`;
}

/** Sends a saved-key session through login once; the returned URL is always same-origin. */
export function redirectToLoginForRememberedKey(
  location: CurrentLocation,
  navigate: (url: string) => void,
): boolean {
  if (location.pathname === "/dashboard/login" || !readRememberedApiKey()) return false;
  navigate(loginUrlForLocation(location));
  return true;
}

export function signalSessionExpired(): void {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT));
  }
}

export function readCsrfToken(cookie = document.cookie): string {
  try {
    const match = cookie.match(/(?:^|;\s*)gs_csrf=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : "";
  } catch {
    return "";
  }
}
