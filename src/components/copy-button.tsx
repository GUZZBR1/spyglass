"use client";

import { useState } from "react";

export function CopyButton({ text, label = "Copy for your agent" }: { text: string; label?: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button type="button" aria-live="polite" onClick={() => navigator.clipboard.writeText(text).then(() => setCopied(true))}>
      {copied ? "Copied" : label}
    </button>
  );
}
