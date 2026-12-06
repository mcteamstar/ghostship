import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CopyButton } from "../../src/components/CopyButton";

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => { resolve = res; reject = rej; });
  return { promise, resolve, reject };
}

function writeText() {
  return (navigator as unknown as { clipboard: { writeText: ReturnType<typeof vi.fn> } }).clipboard.writeText;
}

async function clickAndFlush(button: HTMLElement) {
  await act(async () => {
    fireEvent.click(button);
    await Promise.resolve();
  });
}

beforeEach(() => {
  vi.stubGlobal("navigator", { clipboard: { writeText: vi.fn() } });
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("CopyButton feedback", () => {
  it("keeps successive feedback visible for the latest click's full interval", async () => {
    vi.useFakeTimers();
    writeText().mockResolvedValue(undefined);
    render(<CopyButton crewId="crew-alpha" />);
    const button = screen.getByRole("button", { name: "Copy crew ID crew-alpha" });
    await clickAndFlush(button);
    await act(async () => { await vi.advanceTimersByTimeAsync(1_000); });
    await clickAndFlush(button);
    await act(async () => { await vi.advanceTimersByTimeAsync(501); });
    expect(screen.getByRole("status")).toHaveTextContent("Copied crew ID crew-alpha");
    await act(async () => { await vi.advanceTimersByTimeAsync(1_001); });
    expect(screen.getByRole("status")).toBeEmptyDOMElement();
  });

  it("clears earlier feedback while the latest clipboard write is pending", async () => {
    const pending = deferred<void>();
    writeText().mockResolvedValueOnce(undefined).mockReturnValueOnce(pending.promise);
    render(<CopyButton crewId="crew-alpha" />);
    const button = screen.getByRole("button", { name: "Copy crew ID crew-alpha" });
    await clickAndFlush(button);
    expect(screen.getByRole("status")).toHaveTextContent("Copied crew ID crew-alpha");

    fireEvent.click(button);
    expect(screen.getByRole("status")).toBeEmptyDOMElement();
    await act(async () => { pending.resolve(); await pending.promise; });
    expect(screen.getByRole("status")).toHaveTextContent("Copied crew ID crew-alpha");
  });

  it("ignores an older clipboard completion after a newer operation succeeds", async () => {
    const older = deferred<void>();
    const newer = deferred<void>();
    writeText().mockReturnValueOnce(older.promise).mockReturnValueOnce(newer.promise);
    render(<CopyButton crewId="crew-alpha" />);
    const button = screen.getByRole("button", { name: "Copy crew ID crew-alpha" });
    fireEvent.click(button);
    fireEvent.click(button);
    await act(async () => { newer.resolve(); await newer.promise; });
    expect(screen.getByRole("status")).toHaveTextContent("Copied crew ID crew-alpha");
    await act(async () => { older.reject(new Error("older failure")); await older.promise.catch(() => {}); });
    expect(screen.getByRole("status")).toHaveTextContent("Copied crew ID crew-alpha");
  });

  it("ignores an older completion while the latest clipboard write is pending", async () => {
    const older = deferred<void>();
    const newer = deferred<void>();
    writeText().mockReturnValueOnce(older.promise).mockReturnValueOnce(newer.promise);
    render(<CopyButton crewId="crew-alpha" />);
    const button = screen.getByRole("button", { name: "Copy crew ID crew-alpha" });
    fireEvent.click(button);
    fireEvent.click(button);

    await act(async () => { older.resolve(); await older.promise; });
    expect(screen.getByRole("status")).toBeEmptyDOMElement();
    await act(async () => { newer.resolve(); await newer.promise; });
    expect(screen.getByRole("status")).toHaveTextContent("Copied crew ID crew-alpha");
  });

  it("announces clipboard failures", async () => {
    writeText().mockRejectedValue(new Error("permission denied"));
    render(<CopyButton crewId="crew-alpha" />);
    await clickAndFlush(screen.getByRole("button", { name: "Copy crew ID crew-alpha" }));
    expect(screen.getByRole("status")).toHaveTextContent("Could not copy crew ID crew-alpha");
  });

  it("clears its timer and ignores clipboard results after unmount", async () => {
    vi.useFakeTimers();
    const pending = deferred<void>();
    writeText().mockReturnValue(pending.promise);
    const view = render(<CopyButton crewId="crew-alpha" />);
    fireEvent.click(screen.getByRole("button", { name: "Copy crew ID crew-alpha" }));
    view.unmount();
    await act(async () => { pending.resolve(); await pending.promise; });
    expect(vi.getTimerCount()).toBe(0);
  });

  it("cancels a scheduled feedback timer when unmounted", async () => {
    vi.useFakeTimers();
    writeText().mockResolvedValue(undefined);
    const view = render(<CopyButton crewId="crew-alpha" />);
    await clickAndFlush(screen.getByRole("button", { name: "Copy crew ID crew-alpha" }));
    expect(vi.getTimerCount()).toBe(1);
    view.unmount();
    expect(vi.getTimerCount()).toBe(0);
  });
});
