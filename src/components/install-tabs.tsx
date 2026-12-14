"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { CopyButton } from "@/components/copy-button";
import { Typed } from "@/components/typed";

const SITE = "https://spyglass-roan.vercel.app";

const TABS = [
  { id: "macos", label: "macOS", prompt: "$", command: `curl -fsSL ${SITE}/install | sh` },
  { id: "linux", label: "Linux", prompt: "$", command: `curl -fsSL ${SITE}/install | sh` },
  { id: "windows", label: "Windows", prompt: ">", command: `irm ${SITE}/install.ps1 | iex` },
] as const;

type TabId = (typeof TABS)[number]["id"];

function detectOs(): TabId {
  const platform = navigator.platform ?? "";
  const agent = navigator.userAgent ?? "";
  if (/win/i.test(platform) || /windows/i.test(agent)) return "windows";
  if (/mac|iphone|ipad/i.test(platform) || /mac os/i.test(agent)) return "macos";
  return "linux";
}

const subscribe = () => () => {};

export function InstallTabs() {
  const detected = useSyncExternalStore(subscribe, detectOs, () => "linux" as TabId);
  const [chosen, setChosen] = useState<TabId | null>(null);
  const active = chosen ?? detected;
  const setActive = setChosen;

  const tab = TABS.find((item) => item.id === active) ?? TABS[1];

  // The selected tab's box, which slides between tabs. Until it is measured the tab draws itself.
  const list = useRef<HTMLDivElement>(null);
  const [slide, setSlide] = useState<{ left: number; width: number }>();
  useEffect(() => {
    const tabs = list.current;
    if (!tabs || !("ResizeObserver" in window)) return;
    const observer = new ResizeObserver(() => {
      const selected = tabs.querySelector<HTMLElement>('[aria-selected="true"]');
      if (selected) setSlide({ left: selected.offsetLeft, width: selected.offsetWidth });
    });
    observer.observe(tabs);
    // The buttons too: a late font swap can resize them while the list keeps its width.
    tabs.querySelectorAll("button").forEach((button) => observer.observe(button));
    return () => observer.disconnect();
  }, [tab.id]);

  return (
    <div className="install">
      <div ref={list} className="install-tabs" role="tablist" aria-label="Install command by operating system" data-slide={slide ? "" : undefined}>
        {slide && <span className="install-slide" aria-hidden="true" style={{ transform: `translateX(${slide.left}px)`, width: slide.width }} />}
        {TABS.map((item) => (
          <button
            key={item.id}
            type="button"
            role="tab"
            aria-selected={item.id === active}
            onClick={() => setActive(item.id)}
          >
            {item.label}
          </button>
        ))}
      </div>
      <div className="command install-command">
        <code>
          {/* Every command holds the same cell, unseen, so the box does not resize between systems. */}
          {TABS.map((item) => (
            <span key={item.id} className="install-size" aria-hidden="true">
              {item.prompt} {item.command}
            </span>
          ))}
          <span>
            {tab.prompt} <Typed text={tab.command} replayKey={tab.id} />
          </span>
        </code>
        <CopyButton key={tab.id} text={tab.command} label="Copy" />
      </div>
    </div>
  );
}
