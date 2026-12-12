"use client";

import { type FormEvent, type ReactNode, useState, useSyncExternalStore } from "react";
import { LabelScene } from "./label-scene";

const FIELDS: { name: "name" | "email" | "organization"; label: string; type: string; autoComplete: string; max: number }[] = [
  { name: "name", label: "Name", type: "text", autoComplete: "name", max: 100 },
  { name: "email", label: "Work email", type: "email", autoComplete: "email", max: 200 },
  { name: "organization", label: "Organization", type: "text", autoComplete: "organization", max: 150 },
];

const RECORDS = ["Surgery", "Robotics", "Drones", "Security cameras", "Something else"];
const NEEDS = ["Boxes", "Masks", "Keypoints", "Not sure yet"];
const EMAIL = /^[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+$/; // Same rule as the server action.

const complete = (name: string, value: string) => (name === "email" ? EMAIL.test(value.trim()) : Boolean(value.trim()));

/** There is no server behind the form: sending opens the visitor's own email, already written. */
const never = () => () => {};
const LIMIT = 1900; // Some mail handlers drop or cut longer mailto links.

export function DemoForm({ contact, children }: { contact: string; children: ReactNode }) {
  const [opened, setOpened] = useState<"full" | "copied" | "manual" | null>(null);
  // False on the server: before the script runs, submitting would put the answers in the address bar.
  const ready = useSyncExternalStore(never, () => true, () => false);
  const [filled, setFilled] = useState<Record<string, boolean>>({});
  const [length, setLength] = useState(0);
  const [request, setRequest] = useState("");
  const done = FIELDS.filter((field) => filled[field.name]).length;

  const track = (event: FormEvent<HTMLFormElement>) => {
    const { name, value } = event.target as HTMLInputElement;
    setOpened(null); // What was prepared no longer matches the form.
    if (name === "message") setLength(value.length);
    else setFilled((old) => ({ ...old, [name]: complete(name, value) }));
  };

  const send = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const read = (key: string) => String(form.get(key) ?? "").trim();
    const body = [
      `Name: ${read("name")}`,
      `Work email: ${read("email")}`,
      `Organization: ${read("organization")}`,
      `Records: ${read("record") || "-"}`,
      `Needs labeled: ${form.getAll("need").join(", ") || "-"}`,
      "",
      read("message"),
    ].join("\n");
    const draft = (text: string) => `mailto:${contact}?subject=${encodeURIComponent("Spyglass beta access")}&body=${encodeURIComponent(text)}`;
    let url = draft(body);
    let result: "full" | "copied" | "manual" = "full";
    if (url.length > LIMIT) {
      try {
        await navigator.clipboard.writeText(body); // Also throws where there is no clipboard.
        result = "copied";
      } catch {
        result = "manual";
      }
      url = draft("Paste your request here.");
    }
    window.location.href = url;
    setRequest(body);
    setOpened(result);
  };

  const art = (
    <div className="demo-art">
      {children}
      <LabelScene done={done} />
      <p className="demo-progress" aria-live="polite">
        {done === FIELDS.length ? "Frame labeled. Ready for review." : `${done} of ${FIELDS.length} labeled. Fill in the form to label the frame.`}
      </p>
    </div>
  );

  return (
    <>
      {art}
      <form onSubmit={send} onInput={track} className="demo-form">
      <fieldset>
        <legend>What do you record?</legend>
        {RECORDS.map((option) => (
          <label key={option} className="chip">
            <input type="radio" name="record" value={option} />
            <span>{option}</span>
          </label>
        ))}
      </fieldset>
      <fieldset>
        <legend>What do you need labeled?</legend>
        {NEEDS.map((option) => (
          <label key={option} className="chip">
            <input type="checkbox" name="need" value={option} />
            <span>{option}</span>
          </label>
        ))}
      </fieldset>
      {FIELDS.map((field) => (
        <label key={field.name} className={`field-${field.name}`}>
          <span>
            {field.label}
            {filled[field.name] && <b aria-hidden="true"> ✓</b>}
          </span>
          <input
            name={field.name}
            type={field.type}
            autoComplete={field.autoComplete}
            maxLength={field.max}
            pattern={field.name === "email" ? "[^\\s@<>]+@[^\\s@<>]+\\.[^\\s@<>]+" : undefined}
            required
          />
        </label>
      ))}
      <label>
        <span className="counted">
          Anything else we should know? (optional)
          <output aria-hidden="true">{length}/1500</output>
        </span>
        <textarea name="message" rows={3} maxLength={1500} />
      </label>
      <small>This opens your email app with your answers filled in. Nothing is sent until you send it. Do not include patient information.</small>
      {opened && (
        <p className="demo-done" role="status">
          {opened === "copied" && "Your answers were long, so they were copied. Paste them into the email. "}
          {opened === "manual" && "Your request was too long for the link. Copy all of the text below into the email. "}
          Check your email app and press send. If nothing opened, write to {contact}.
        </p>
      )}
      {opened === "manual" && (
        <label>
          <span>Your full request</span>
          <textarea readOnly rows={8} value={request} onFocus={(event) => event.currentTarget.select()} />
        </label>
      )}
      {contact ? (
        <button type="submit" disabled={!ready}>
          Request access →
        </button>
      ) : (
        <p className="demo-done">Access requests are not open right now.</p>
      )}
      {contact && (
        <noscript>
          <a href={`mailto:${contact}`}>Email {contact} to request access</a>
        </noscript>
      )}
      </form>
    </>
  );
}
