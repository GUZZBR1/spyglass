"use client";

import { useEffect, useRef, useState } from "react";

const RESET_AFTER_MS = 2000;

export function CopyButton({ text, label = "Copy for your agent" }: { text: string; label?: string }) {
  const [copied, setCopied] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);

  // The "Copied" note goes back to the label after a moment; a pending reset is dropped on unmount.
  useEffect(() => () => clearTimeout(timer.current), []);

  const copy = () =>
    navigator.clipboard.writeText(text).then(() => {
      setCopied(true);
      clearTimeout(timer.current);
      timer.current = setTimeout(() => setCopied(false), RESET_AFTER_MS);
    });

  return (
    <button type="button" aria-live="polite" onClick={copy}>
      {copied ? "Copied" : label}
    </button>
  );
}
