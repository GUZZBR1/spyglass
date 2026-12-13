"use client";

import { useState, useSyncExternalStore } from "react";
import { CopyButton } from "@/components/copy-button";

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

  return (
    <div className="install">
      <div className="install-tabs" role="tablist" aria-label="Install command by operating system">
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
          {tab.prompt} {tab.command}
        </code>
        <CopyButton text={tab.command} label="Copy" />
      </div>
    </div>
  );
}
