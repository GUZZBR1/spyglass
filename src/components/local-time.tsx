"use client";

import { useSyncExternalStore } from "react";

const subscribe = (tick: () => void) => {
  const id = setInterval(tick, 1000);
  return () => clearInterval(id);
};
const now = () => new Date().toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });

/** Empty on the server, which cannot know the visitor's clock. */
export function LocalTime() {
  const time = useSyncExternalStore(subscribe, now, () => "");
  return <span className="clock">{time && `Local · ${time}`}</span>;
}
