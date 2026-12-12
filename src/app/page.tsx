import { Benchmark } from "@/components/benchmark";
import { CASE, DATA, type Evidence } from "@/components/evidence";
import { EvidenceStage } from "@/components/evidence-stage";
import { FlowScene, type Step } from "@/components/flow-scene";
import { FrameDemo } from "@/components/frame-demo";
import { CopyButton } from "@/components/copy-button";
import { HeroScene } from "@/components/hero-scene";
import { Opening } from "@/components/opening";

// Public on purpose: it is in the page's mail link.
const CONTACT = process.env.NEXT_PUBLIC_CONTACT_EMAIL;
const MAILTO = `mailto:${CONTACT}?subject=${encodeURIComponent("Spyglass beta access")}&body=${encodeURIComponent("Name:\nOrganization:\nWhat do you want to annotate?\n")}`;

const AGENT_PROMPT = "Read https://spyglass-roan.vercel.app/skill.md and help me set up Spyglass.";
const LD = {
  "@context": "https://schema.org", "@type": "SoftwareApplication", name: "Spyglass", url: "https://spyglass-roan.vercel.app",
  applicationCategory: "DeveloperApplication", operatingSystem: "Linux, macOS, Windows",
  description: "Turn images and video into labeled computer vision datasets by naming what to find. Private beta.",
};

const STEPS: { step: Step; title: string; text: string }[] = [
  { step: "record", title: "Bring hours of video", text: "Raw footage goes in as it is, long and repetitive." },
  { step: "structure", title: "Sample the frames", text: "Frames are taken across the video. Near duplicates can be removed." },
  { step: "review", title: "Get a labeled dataset", text: "SAM 3 proposes boxes and masks. Review them before you train." },
];

function Logo() {
  return (
    <a className="logo" href="#top">
      <svg viewBox="0 0 30 20" width="42" height="28" aria-hidden="true">
        <path fill="currentColor" d="M10.5 0h9v9h-9zM21 0h9v9h-9zM0 10.5h9v9H0zM10.5 10.5h9v9h-9z" />
      </svg>
      spyglass
    </a>
  );
}

function Group({ title, note, items }: { title: string; note: string; items: Evidence[] }) {
  return (
    <div className="group">
      <div>
        <h3>{title}</h3>
        <p>{note}</p>
      </div>
      <ul>
        {items.map((item) => (
          <li key={item.figure}>
            <strong>{item.figure}</strong>
            <p>{item.text}</p>
            <a href={item.url}>{item.source}</a>
          </li>
        ))}
      </ul>
    </div>
  );
}

export default function Home() {
  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(LD) }} />
      <Opening />
      <main id="top">
        <section className="hero">
          <HeroScene />
          <div className="wrap">
            <header>
              <Logo />
              <nav>
                <a href="#how">How it works</a>
                <a href="#benchmark">Benchmark</a>
                <a href="#evidence">Evidence</a>
                <a className="button" href="#demo">
                  Request access
                </a>
              </nav>
            </header>
            <h1>Let your agent see more</h1>
            <p>Turn hours of video into labeled datasets. Keep the frames that matter and discard the rest.</p>
            <a className="hero-cta" href="#demo">
              Request access ▷
            </a>
          </div>
        </section>

        <section className="wrap flow" id="how">
          {STEPS.map((item) => (
            <article key={item.step}>
              <FlowScene step={item.step} />
              <h2>{item.title}</h2>
              <p>{item.text}</p>
            </article>
          ))}
        </section>

        <section className="wrap cli" id="cli">
          <h2>Built for your agent</h2>
          <p>One command from video to dataset. Available to invited teams.</p>
          <p className="agent">
            <code>{AGENT_PROMPT}</code>
            <CopyButton text={AGENT_PROMPT} />
          </p>
          <pre>
            <code>{`$ spyglass annotate ./video.mp4 --objects "hand,screwdriver" \\
    --frames 200 --format yolo-seg --max-credits 200`}</code>
          </pre>
          <p>
            <a href="/docs.md">Documentation</a> · <a href="/skill.md">Agent skill</a> · <a href="/llms.txt">llms.txt</a> ·{" "}
            <a href="https://github.com/santleme/spyglass">Source</a>
          </p>
        </section>

        <section className="wrap curate">
          <h2>Less footage, better labels</h2>
          <p>Label the frames that teach a model something new.</p>
          <FrameDemo />
        </section>

        <Benchmark />

        <section className="wrap evidence" id="evidence">
          <h2>Why it matters</h2>
          <p>Third-party research and cases. These are not Spyglass results.</p>
          <EvidenceStage />
          <Group title="Preparing data" note="Survey of 709 visual AI professionals, commissioned by Voxel51." items={DATA} />
          <Group title="Frame selection in practice" note="Surgical video, reported by the tool's vendor." items={CASE} />
        </section>
        <section className="demo" id="demo">
          <div className="wrap">
            <div>
              <h2>Join the private beta</h2>
              <p>Access is by invitation. Tell us what you need labeled and we will reply with a link and credits.</p>
            </div>
            {CONTACT ? (
              <a className="mail" href={MAILTO}>
                Email us for access →
              </a>
            ) : (
              <p>Access requests are closed for now.</p>
            )}
          </div>
        </section>
      </main>
      <footer>
        <div className="wrap">
          <Logo />
          <p>Video curation and labeling for computer vision.</p>
        </div>
        <nav className="statusbar" aria-label="Shortcuts">
          <a href="#top">[spyglass]</a>
          <a href="#how">0:how</a>
          <a href="#benchmark">bench</a>
          <a href="#evidence">1:evidence</a>
          <a href="#demo">2:access</a>
        </nav>
      </footer>
    </>
  );
}
