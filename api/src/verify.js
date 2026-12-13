/** Selective visual verification of discovered concepts with Clef-2 (Workers AI).
 *
 * Only ambiguous concepts are checked: a category conflict (the extractor
 * assigned more than one category) or a head word that is a body part / food
 * cut, where text alone cannot decide ("chicken wing" the food vs the wing
 * of a live chicken). Measured 2026-12-13: absent concepts score 0.006-0.010,
 * present ones mostly above 0.77, so 0.05 separates them with a wide margin.
 * Verification never fails the job: no AI binding or any error leaves the
 * concept in place with verified: null.
 */

const AMBIGUOUS_HEADS = new Set([
  "wing", "leg", "breast", "thigh", "tail", "paw", "head", "eye", "ear",
  "hand", "foot", "arm", "neck", "nose", "mouth", "finger", "toe", "horn",
  "glasses", "glass",
]);
const THRESHOLD = 0.05;
const MAX_VERIFIED = 20;

export function isAmbiguous(concept) {
  const categories = concept.categories ?? {};
  if (Object.keys(categories).length > 1) return true;
  const head = String(concept.name ?? "").trim().toLowerCase().split(/\s+/).at(-1);
  return AMBIGUOUS_HEADS.has(head);
}

function base64(bytes) {
  let binary = "";
  for (let i = 0; i < bytes.length; i += 0x8000)
    binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(binary);
}

/**
 * Mutates report.concepts: drops verified-absent concepts, marks the rest
 * verified true (checked, present) or null (not checked / check failed).
 * `readFrame(index)` returns the sampled frame bytes or null.
 */
export async function verifyConcepts(ai, report, readFrame) {
  const concepts = Array.isArray(report.concepts) ? report.concepts : [];
  for (const concept of concepts) concept.verified = null;
  if (!ai || typeof ai.run !== "function") return report;

  const ambiguous = concepts.filter(isAmbiguous)
    .sort((a, b) => (b.frames_seen ?? 0) - (a.frames_seen ?? 0))
    .slice(0, MAX_VERIFIED);
  // One Clef call per frame, grouping the ambiguous concepts seen in it.
  const byFrame = new Map();
  for (const concept of ambiguous) {
    const frame = Array.isArray(concept.frame_indices) && concept.frame_indices.length
      ? concept.frame_indices[0] : 0;
    if (!byFrame.has(frame)) byFrame.set(frame, []);
    byFrame.get(frame).push(concept);
  }

  const absent = new Set();
  for (const [frame, group] of byFrame) {
    try {
      const bytes = await readFrame(frame);
      if (!bytes) continue;
      const questions = {};
      group.forEach((concept, i) => {
        questions[`q${i}`] = {
          type: "noul",
          instructions: `Is there a ${concept.name} visible in this image?`,
        };
      });
      const response = await ai.run("@cf/cloudflare/clef-2", {
        model: "clef-2",
        state: "A sampled frame from the user's input.",
        images: [`data:image/jpeg;base64,${base64(bytes)}`],
        questions,
      });
      group.forEach((concept, i) => {
        const answer = response?.answers?.[`q${i}`];
        const probability = typeof answer === "number" ? answer : answer?.noul;
        if (typeof probability !== "number") return;
        if (probability < THRESHOLD) absent.add(concept);
        else concept.verified = true;
      });
    } catch {
      // Verification is best-effort evidence, never a reason to fail a paid job.
    }
  }
  report.concepts = concepts.filter((concept) => !absent.has(concept));
  return report;
}
