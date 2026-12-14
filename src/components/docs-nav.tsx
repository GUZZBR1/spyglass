"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";

type Item = { slug: string; group: string; title: string };

// Groups that start closed. The group of the current page is always open. The choice is not kept between visits.
const COLLAPSIBLE = new Set(["Core features", "Use cases"]);

/** The list of every page. */
export function DocsNavList({ pages, current }: { pages: Item[]; current?: string }) {
  const [opened, setOpened] = useState<ReadonlySet<string>>(new Set());
  const currentGroup = pages.find((page) => page.slug === current)?.group;
  const toggle = (group: string) => {
    const next = new Set(opened);
    if (!next.delete(group)) next.add(group);
    setOpened(next);
  };
  return (
    <nav className="docs-nav" aria-label="Documentation">
      {[...new Set(pages.map((page) => page.group))].map((group) => {
        // The current page's group cannot close, so its title is plain text, not a button that does nothing.
        const collapsible = COLLAPSIBLE.has(group) && group !== currentGroup;
        const open = !collapsible || opened.has(group);
        const id = `docs-group-${group.toLowerCase().replace(/\W+/g, "-")}`;
        return (
          <div key={group} className="docs-group">
            <p className="docs-group-title">
              {collapsible ? (
                <button type="button" className="docs-group-toggle" aria-expanded={open} aria-controls={id} onClick={() => toggle(group)}>
                  {group}
                  <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
                    <path d="m9 6 6 6-6 6" />
                  </svg>
                </button>
              ) : (
                group
              )}
            </p>
            <ul id={id} hidden={!open}>
              {pages.filter((page) => page.group === group).map((page) => (
                <li key={page.slug}>
                  <Link href={`/docs/${page.slug}`} aria-current={page.slug === current ? "page" : undefined}>
                    {page.title}
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        );
      })}
    </nav>
  );
}

/** The sidebar lives in the layout, so it keeps its scroll position between pages. */
export function DocsNav({ pages }: { pages: Item[] }) {
  const pathname = usePathname();
  // /docs shows the first page.
  return <DocsNavList pages={pages} current={pathname === "/docs" ? pages[0].slug : pathname.replace(/^\/docs\//, "")} />;
}
