/** What is known about the run, built only from what the server and this machine have measured.
 *  Every renderer draws this; none of them adds progress of its own. */

import { terminalLines } from "../safe.js";

export type FrameProgress = { stage: string; frames_total: number | null; frames_processed: number; frames_labeled: number; frames_failed: number };
export type JobSnapshot = { id: string; state: string; config?: Record<string, unknown>; progress?: FrameProgress; report?: { images?: number } | null };

export type StepId = "upload" | "discover" | "label" | "export";
export type StepStatus = "pending" | "active" | "done" | "failed";
export type Step = { id: StepId; status: StepStatus; text: string };

/** Step texts carry file names: printed raw, their control characters could rewrite the screen. */
const safe = (text: string) => terminalLines([text]).slice(0, -1);

const PENDING: Record<StepId, string> = { upload: "Upload files", discover: "Discover objects", label: "Label frames", export: "Export dataset" };

export type State = {
  steps: Step[];
  /** The job on screen completed: the bar is full even without frame counts. */
  done: boolean;
  /** The step the bar and the headline describe. */
  current: StepId | null;
  headline: string;
  jobId: string | null;
  processed: number;
  total: number | null;
  failed: number;
};

export const newState = (plan: StepId[] = []): State => ({
  steps: plan.map((id) => ({ id, status: "pending", text: PENDING[id] })),
  current: null, headline: "Starting", jobId: null, processed: 0, total: null, failed: 0, done: false,
});

/** The bar's fill, or null when there is no total to measure against. */
export const fraction = (state: State): number | null => state.total ? state.processed / state.total : state.done ? 1 : null;

function mark(state: State, id: StepId, status: StepStatus, text: string): void {
  let step = state.steps.find((s) => s.id === id);
  if (!step) state.steps.push(step = { id, status, text });
  Object.assign(step, { status, text: safe(text) });
  if (status === "active") { state.current = id; state.headline = step.text; }
}

const files = (n: number) => `${n} file${n === 1 ? "" : "s"}`;

/** Events raised by this machine: transfers it can count itself. */
export function onEvent(state: State, event: string, data: Record<string, unknown>): void {
  if (event === "downloading") mark(state, "upload", "active", `Fetching ${data.file}`);
  if (event === "upload_part") mark(state, "upload", "active", `Uploading ${data.file}, part ${data.part}/${data.parts}`);
  if (event === "uploaded") {
    const done = data.files === data.total;
    mark(state, "upload", done ? "done" : "active", done ? `Uploaded ${files(data.total as number)}` : `Uploading ${data.files}/${data.total}`);
    if (done) state.headline = "Waiting to start";
  }
  if (event === "download") {
    mark(state, "export", "active", `Downloading dataset ${data.files}/${data.total}`);
  }
  if (event === "job.reconnecting") state.headline = "Connection lost, retrying";
}

/** A job as the API described it on this poll. */
export function onJob(state: State, job: JobSnapshot): void {
  const id: StepId = job.config?.kind === "discover" ? "discover" : "label";
  if (job.id !== state.jobId) Object.assign(state, { jobId: job.id, processed: 0, total: null, failed: 0, done: false });
  const upload = state.steps.find((s) => s.id === "upload");
  // Past "uploading", the files are there, even when another run sent them.
  if (upload && job.state !== "uploading" && upload.status !== "done") mark(state, "upload", "done", "Files uploaded");

  // An annotation job only exists once discovery is over, even when a resumed run never saw it.
  const discovery = state.steps.find((s) => s.id === "discover");
  if (id === "label" && discovery?.status === "pending") mark(state, "discover", "done", "Object discovery complete");

  const progress = job.progress;
  if (progress) Object.assign(state, { processed: progress.frames_processed, total: progress.frames_total, failed: progress.frames_failed });
  const doing = id === "discover" ? "Discovering objects" : "Labeling frames";
  const counted = state.total ? ` — ${state.processed}/${state.total}` : "";
  const complete = () => {
    const failed = state.failed ? `, ${state.failed} failed` : "";
    mark(state, id, "done", id === "discover" ? "Object discovery complete" : `Labeled ${state.total ? `${state.processed - state.failed}/${state.total} frames` : "frames"}${failed}`);
  };

  if (job.state === "queued") mark(state, id, "active", "Queued, waiting for a GPU");
  else if (job.state === "processing") {
    if (progress?.stage === "exporting") {
      complete();
      // Only the annotation job writes a dataset; discovery just wraps up.
      if (id === "label") mark(state, "export", "active", "Exporting dataset");
      else state.headline = "Finishing discovery";
      state.current = id; // the bar keeps describing the frames
    } else mark(state, id, "active", !progress ? "Processing"
      : progress.stage === "extracting" || !progress.frames_total ? "Extracting frames" : doing + counted);
    state.current = id;
  } else if (job.state === "completed") {
    // Finished is finished, even from a server that reports no frame counts.
    state.done = true;
    if (state.total) state.processed = state.total;
    state.current = id;
    complete();
    state.headline = state.steps.find((s) => s.id === id)!.text;
  } else if (job.state === "failed" || job.state === "cancelled") {
    state.current = id;
    state.headline = job.state === "failed" ? "Job failed" : "Job cancelled";
    mark(state, id, "failed", state.headline + counted);
  }
}

/** The command finished: what was under way is done, or is where it stopped. */
export function finish(state: State, ok: boolean): void {
  for (const step of state.steps) {
    if (step.status !== "active") continue;
    step.status = ok ? "done" : "failed";
    if (ok && step.id === "export") step.text = state.headline = "Dataset ready";
  }
}
