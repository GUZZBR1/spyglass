"use client";

import Link from "next/link";
import { type ReactNode, useEffect, useRef, useSyncExternalStore } from "react";
import { DocsSearch } from "./docs-search";
import { LogoMark } from "./logo-mark";

const KEY = "spyglass-docs-theme";
const EVENT = "spyglass-docs-theme-change";

type Theme = "system" | "light" | "dark";

// The choice lives in localStorage. useSyncExternalStore keeps the server and the first client render equal.
function subscribe(callback: () => void) {
  window.addEventListener(EVENT, callback);
  window.addEventListener("storage", callback);
  return () => {
    window.removeEventListener(EVENT, callback);
    window.removeEventListener("storage", callback);
  };
}
// Blocked site storage makes even touching localStorage throw; the choice
// then lives in memory for the session and the system theme is the default.
let memoryTheme: Theme | null = null;
const readTheme = (): Theme => {
  if (memoryTheme) return memoryTheme;
  try {
    const saved = window.localStorage.getItem(KEY);
    return saved === "light" || saved === "dark" ? saved : "system";
  } catch {
    return "system";
  }
};
const serverTheme = (): Theme => "system";

// The OS setting, read live: a change there re-renders the header. Same query as the CSS for data-theme="system".
const SYSTEM_DARK = "(prefers-color-scheme: dark)";
function subscribeSystem(callback: () => void) {
  const query = window.matchMedia(SYSTEM_DARK);
  query.addEventListener("change", callback);
  return () => query.removeEventListener("change", callback);
}
const systemIsDark = () => window.matchMedia(SYSTEM_DARK).matches;
const serverSystemIsDark = () => false;

// Inline icons, drawn in currentColor. Dark theme shows the sun (switch to light), light shows the moon.
function SunIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true" focusable="false">
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41" />
    </svg>
  );
}

function MoonIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" aria-hidden="true" focusable="false">
      <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
    </svg>
  );
}

/** Header of the docs: brand, search, theme switch. Light and dark follow the system unless the reader picks one. */
export function DocsShell({ children }: { children: ReactNode }) {
  const theme = useSyncExternalStore(subscribe, readTheme, serverTheme);
  const systemDark = useSyncExternalStore(subscribeSystem, systemIsDark, serverSystemIsDark);
  // The theme on screen. "system" follows the OS, so the toggle starts from that, not from the stored value.
  const dark = theme === "dark" || (theme === "system" && systemDark);
  const shell = useRef<HTMLDivElement>(null);

  // Anchor offset and search height follow the real header height, which
  // grows when the actions wrap on narrow screens.
  useEffect(() => {
    const header = shell.current?.querySelector(".docs-header");
    if (!header || !shell.current) return;
    const publish = () =>
      shell.current?.style.setProperty("--docs-header-h", `${header.getBoundingClientRect().height}px`);
    publish();
    const observer = new ResizeObserver(publish);
    observer.observe(header);
    return () => observer.disconnect();
  }, []);

  const toggle = () => {
    const next: Theme = dark ? "light" : "dark";
    memoryTheme = next;
    try {
      window.localStorage.setItem(KEY, next);
    } catch {
      // Persistence is best-effort; the in-memory choice still applies.
    }
    window.dispatchEvent(new Event(EVENT));
  };

  return (
    <div className="docs-shell" data-theme={theme} ref={shell}>
      <header className="docs-header">
        <Link href="/" className="docs-brand"><LogoMark width={45} height={30} />spyglass</Link>
        <DocsSearch />
        <div className="docs-header-actions">
          <button
            type="button"
            className="docs-theme"
            onClick={toggle}
            aria-label="Switch between light and dark"
            title={dark ? "Light mode" : "Dark mode"}
          >
            {dark ? <SunIcon /> : <MoonIcon />}
          </button>
          <Link href="/#demo" className="docs-request">Request access</Link>
        </div>
      </header>
      <div className="wrap docs-main">{children}</div>
    </div>
  );
}
