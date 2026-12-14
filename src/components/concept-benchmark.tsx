import Link from "next/link";

/**
 * Concept-batching benchmark, December 2026. Every number is measured and
 * recorded in benchmarks/results/2026-12-14-concept-batch-gt-validation300.json;
 * the full methodology lives in /docs/benchmarks.
 */
const STATS = [
  { value: "33%", label: "Higher throughput", note: "5–10 concepts" },
  { value: "10.4%", label: "Lower estimated inference cost", note: "per 1,000 frames" },
  { value: "−0.05pp", label: "Recall variation", note: "against ground truth" },
];

const BANDS = [
  { concepts: "1–2 concepts", serial: 1.0, spyglass: 1.0 },
  { concepts: "3–4 concepts", serial: 1.0, spyglass: 1.12 },
  { concepts: "5–10 concepts", serial: 1.0, spyglass: 1.33 },
];

const MAX = 1.33;

export function ConceptBenchmark() {
  return (
    <section className="concept-bench" id="concept-benchmark">
      <div className="wrap">
        <p className="concept-bench-eyebrow">Spyglass benchmark — December 2026</p>
        <h2>Same model. Better performance.</h2>

        <div className="concept-bench-stats">
          {STATS.map((stat) => (
            <div key={stat.label}>
              <strong>{stat.value}</strong>
              <span>{stat.label}</span>
              <small>{stat.note}</small>
            </div>
          ))}
        </div>

        <div className="concept-bench-chart">
          <h3>Multi-concept labeling throughput</h3>
          <div className="concept-bench-legend" aria-hidden="true">
            <span className="serial">SAM 3 serial</span>
            <span className="ours">Spyglass</span>
          </div>
          <dl>
            {BANDS.map((band) => (
              <div key={band.concepts}>
                <dt>{band.concepts}</dt>
                <dd>
                  <span className="concept-bench-bar serial" style={{ width: `${(band.serial / MAX) * 100}%` }}>
                    <span className="sr-only">SAM 3 serial: </span>
                    <b>{band.serial.toFixed(2)}×</b>
                  </span>
                  <span className="concept-bench-bar ours" style={{ width: `${(band.spyglass / MAX) * 100}%` }}>
                    <span className="sr-only">Spyglass: </span>
                    <b>{band.spyglass.toFixed(2)}×</b>
                  </span>
                </dd>
              </div>
            ))}
          </dl>
        </div>

        <p className="concept-bench-note">
          300 independent COCO images. NVIDIA L4. Same SAM 3 weights. Quality within pre-declared margins.
        </p>
        <Link className="concept-bench-link" href="/docs/benchmarks">
          View methodology and results →
        </Link>
      </div>
    </section>
  );
}
