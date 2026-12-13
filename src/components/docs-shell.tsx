"use client";

import Link from "next/link";
import { type ReactNode, useSyncExternalStore } from "react";
import { DocsSearch } from "./docs-search";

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
const readTheme = (): Theme => {
  const saved = localStorage.getItem(KEY);
  return saved === "light" || saved === "dark" ? saved : "system";
};
const serverTheme = (): Theme => "system";

/** Header of the docs: brand, search, theme switch. Light and dark follow the system unless the reader picks one. */
export function DocsShell({ children }: { children: ReactNode }) {
  const theme = useSyncExternalStore(subscribe, readTheme, serverTheme);

  const toggle = () => {
    const next = theme === "dark" ? "light" : "dark";
    localStorage.setItem(KEY, next);
    window.dispatchEvent(new Event(EVENT));
  };

  return (
    <div className="docs-shell" data-theme={theme}>
      <header className="docs-header">
        <Link href="/" className="docs-brand">spyglass</Link>
        <DocsSearch />
        <div className="docs-header-actions">
          <Link href="/docs">Docs</Link>
          <button type="button" onClick={toggle} aria-label="Switch between light and dark">
            {theme === "dark" ? "Light mode" : "Dark mode"}
          </button>
          <Link href="/#demo" className="docs-request">Request access</Link>
        </div>
      </header>
      <div className="wrap docs-main">{children}</div>
    </div>
  );
}
