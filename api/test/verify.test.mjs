import assert from "node:assert/strict";
import { test } from "node:test";
import { isAmbiguous, verifyConcepts } from "../src/verify.js";

const frame = async () => new Uint8Array([1, 2, 3]);

test("only category conflicts and body-part heads are ambiguous", () => {
  assert.equal(isAmbiguous({ name: "cat", categories: { animal: 2 } }), false);
  assert.equal(isAmbiguous({ name: "chicken wing", categories: { food: 1 } }), true);
  assert.equal(isAmbiguous({ name: "glasses", categories: { physical_object: 1, clothing: 1 } }), true);
  assert.equal(isAmbiguous({ name: "table", categories: { furniture: 1, physical_object: 1 } }), true);
});

test("verified-absent concepts drop, present stay verified, others untouched", async () => {
  const calls = [];
  const ai = {
    run: async (model, input) => {
      calls.push({ model, input });
      const answers = {};
      for (const [key, question] of Object.entries(input.questions))
        answers[key] = { noul: question.instructions.includes("chicken wing") ? 0.008 : 0.93 };
      return { answers };
    },
  };
  const report = { concepts: [
    { name: "cat", categories: { animal: 2 }, frames_seen: 2, frame_indices: [0] },
    { name: "chicken wing", categories: { food: 1 }, frames_seen: 1, frame_indices: [0] },
    { name: "glasses", categories: { physical_object: 1, clothing: 1 }, frames_seen: 1, frame_indices: [0] },
  ] };
  await verifyConcepts(ai, report, frame);
  assert.deepEqual(report.concepts.map((c) => [c.name, c.verified]), [["cat", null], ["glasses", true]]);
  assert.equal(calls.length, 1, "one Clef call groups the frame's ambiguous concepts");
  assert.equal(calls[0].model, "@cf/cloudflare/clef-2");
  assert.equal(calls[0].input.model, "clef-2");
  assert.match(calls[0].input.images[0], /^data:image\/jpeg;base64,/);
});

test("no AI binding or a failing check keeps every concept, verified null", async () => {
  const concepts = () => [{ name: "chicken wing", categories: { food: 1 }, frames_seen: 1, frame_indices: [0] }];
  const noAi = { concepts: concepts() };
  await verifyConcepts(undefined, noAi, frame);
  assert.deepEqual(noAi.concepts.map((c) => c.verified), [null]);
  const failing = { concepts: concepts() };
  await verifyConcepts({ run: async () => { throw new Error("down"); } }, failing, frame);
  assert.deepEqual(failing.concepts.map((c) => [c.name, c.verified]), [["chicken wing", null]]);
});
