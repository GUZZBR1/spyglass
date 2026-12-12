import type { ReactNode } from "react";

/** Wraps the logo: hovering or focusing it opens a dictionary entry about the name. */
export function Definition({ id, children }: { id: string; children: ReactNode }) {
  return (
    <span className="define" aria-describedby={id}>
      {children}
      <span className="entry" role="tooltip" id={id}>
        <span className="headword">spy·glass</span>
        <span className="phonetic">/ˈspaɪ.ɡlæs/ · noun</span>
        <span className="sense">
          <b>1.</b> A small telescope, held in the hand, for seeing what is far away.
        </span>
        <span className="sense">
          <b>2.</b> A tool that goes through hours of video, keeps the frames that matter and helps label them.
        </span>
        <span className="usage">“Point the spyglass at the footage.”</span>
      </span>
    </span>
  );
}
