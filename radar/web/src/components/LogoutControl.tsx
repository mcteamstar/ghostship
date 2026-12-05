import { useState } from "react";
import { clearRememberedApiKey, readCsrfToken, readRememberedApiKey } from "../auth/rememberedKey";

type LogoutStatus = "ready" | "pending" | "failed";

export function LogoutControl({ navigate = (url) => { window.location.href = url; } }: {
  navigate?: (url: string) => void;
}) {
  const [visible, setVisible] = useState(() => !!readRememberedApiKey());
  const [status, setStatus] = useState<LogoutStatus>("ready");
  const [message, setMessage] = useState("");

  if (!visible && status === "ready") return null;

  async function logout() {
    setMessage("");
    setStatus("pending");
    setVisible(false);

    if (!clearRememberedApiKey()) {
      setMessage("The saved key could not be cleared, so logout was not attempted.");
      setStatus("failed");
      return;
    }

    const form = new FormData();
    form.set("csrf_token", readCsrfToken());
    try {
      const response = await fetch("/dashboard/logout", {
        method: "POST",
        credentials: "include",
        body: form,
      });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      setStatus("ready");
      navigate("/dashboard/login");
    } catch {
      setMessage("Logout could not be confirmed. Session revocation may not have completed.");
      setStatus("failed");
    }
  }

  return (
    <div className="radar-controls radar-logout">
      {message && <span role="status">{message}</span>}
      <button type="button" disabled={status === "pending"} onClick={() => void logout()}>
        {status === "pending" ? "Logging out…" : status === "failed" ? "Retry logout" : "Logout"}
      </button>
    </div>
  );
}
