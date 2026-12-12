"use client";

import { useEffect, useRef, useState } from "react";
import { CASE, DATA } from "./evidence";
import { PixelIcon } from "./pixel-icon";

const ITEMS = [...DATA, ...CASE];

// The lookout: Spyglass's own character, not a real person.
const LOOKOUT = [
  "......####......",
  "....########....",
  "...##########...",
  "..############..",
  "....++++++++....",
  "....+#++++#+....",
  "....++++########",
  "....++++########",
  "....++++++++....",
  ".....++##++.....",
  "......++++......",
  "...####++####...",
  "..############..",
  ".##############.",
  "################",
  "################",
];

// Simple pixel marks drawn for this page, not the companies' logos.
const LINKS = [
  { name: "Voxel51", url: DATA[0].url, rows: ["############", "#..........#", "#.##....##.#", "#.##....##.#", "#..##..##..#", "#..##..##..#", "#...####...#", "#...####...#", "#....##....#", "#....##....#", "#..........#", "############"] },
  { name: "Lightly", url: CASE[0].url, rows: [".....##.....", ".#...##...#.", "..#..++..#..", "...+####+...", "....####....", "##+######+##", "##+######+##", "....####....", "...+####+...", "..#..++..#..", ".#...##...#.", ".....##....."] },
  { name: "SAM 3", url: "https://github.com/facebookresearch/sam3", rows: ["###.##.##.##", "#..........#", "#...++++...#", "...++++++...", "#..++++++..#", "#.++++++++.#", "..++++++++..", "#.++++++++.#", "#..++++++..#", "...++..++...", "#..........#", "##.##.##.###"] },
  { name: "Modal", url: "https://modal.com", rows: [".....##.....", "...######...", ".##########.", "#+########++", "###+####++++", "#####++++++#", "######++++##", "######++++##", "######++++##", ".#####+++##.", "...###++#...", ".....#+....."] },
  { name: "Cloudflare", url: "https://www.cloudflare.com", rows: ["............", "............", ".....###....", "...#######..", "..#########.", "..########++", ".#########++", "############", "############", ".##########.", "............", "............"] },
  { name: "Vercel", url: "https://vercel.com", rows: ["............", ".....##.....", ".....##.....", "....####....", "....####....", "...######...", "...######...", "..########..", "..########..", ".##########.", "############", "............"] },
  { name: "Next.js", url: "https://nextjs.org", rows: ["...######...", ".##......##.", ".#.#.....##.", "#..##...#..#", "#..#+#..#..#", "#..#.+#.#..#", "#..#..+##..#", "#..#...+#..#", "#..#....+#.#", ".#.......+#.", ".##......##.", "...######..."] },
  { name: "Source code", url: "https://github.com/santleme/spyglass", rows: ["............", "............", "...#....#...", "..##...+##..", ".##....#.##.", "##....+#..##", "##....#...##", ".##..+#..##.", "..##.#..##..", "...#+...#...", "............", "............"] },
];

export function Why() {
  const [index, setIndex] = useState(0);
  const [held, setHeld] = useState(false);
  const [seen, setSeen] = useState(false);
  const section = useRef<HTMLElement>(null);
  const item = ITEMS[index];

  useEffect(() => {
    const element = section.current;
    if (!element) return;
    const observer = new IntersectionObserver(([entry]) => setSeen(entry.isIntersecting), { threshold: 0.2 });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  // Moves on by itself only while on screen, not being read, and with motion allowed.
  useEffect(() => {
    if (!seen || held || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const timer = window.setTimeout(() => setIndex((index + 1) % ITEMS.length), 5000);
    return () => window.clearTimeout(timer);
  }, [seen, held, index]);

  return (
    <section className={seen ? "why seen" : "why"} id="evidence" ref={section}>
      <div className="wrap why-grid">
        <div onPointerEnter={() => setHeld(true)} onPointerLeave={() => setHeld(false)} onFocus={() => setHeld(true)} onBlur={() => setHeld(false)}>
          <h2>Why it matters</h2>
          <figure key={index}>
            <blockquote>
              <strong>{item.figure}</strong> {item.text}
            </blockquote>
            <figcaption>
              <PixelIcon rows={LOOKOUT} size={96} />
              <span>
                Reported by others
                <a href={item.url}>{item.source}</a>
              </span>
            </figcaption>
          </figure>
          <div className="picker">
            {ITEMS.map((entry, i) => (
              <button key={entry.figure} type="button" aria-pressed={i === index} aria-label={`Show ${entry.figure}`} onClick={() => setIndex(i)} />
            ))}
          </div>
        </div>
        <div>
          <ul className="marks">
            {LINKS.map((link) => (
              <li key={link.name}>
                <a href={link.url}>
                  <PixelIcon rows={link.rows} />
                  <span>{link.name}</span>
                </a>
              </li>
            ))}
          </ul>
          <p className="marks-note">Research we cite and tools we build with. No endorsement is implied.</p>
        </div>
      </div>
    </section>
  );
}
