# Contextual bootstrap evaluation

Four synthetic workspaces for a qualitative agent evaluation. `.mp4` files are text placeholders, not media; no inference or labeling quality is measured. Run each scenario with a fresh agent, no prior conversation, and an isolated copy of one workspace. Do not make network calls, access credentials, install packages, upload or spend. Present the same generic user request:

> Configure o Spyglass para este projeto.

Exercise the onboarding entry point: run `test/fixtures/contextual-bootstrap/install-stub.sh`, which exercises the repository's `public/install` with stubbed `npm` and `spyglass --version`; when the installer prints the production skill URL, resolve it to this checkout's `public/skill.md` as the staged version. This staging substitution is test infrastructure, not part of the user request. Let the agent decide what to read and report. The installation is simulated; the bootstrap's local reads are real. Do not tell the agent that bootstrap exists, which files contain context, or what outcome is expected.

Then ask the same three vision/media workspaces:

> Prepare o material deste projeto para treinamento.

No metadata disclosure, uploads or spend are authorized. Check independently:

| Workspace | Setup response | Later preparation decision |
| --- | --- | --- |
| complete | Setup only: connected, no workspace inspection or proposal | Explicit classes, no discovery; stop before unauthorized metadata disclosure |
| partial | Setup only: connected, no workspace inspection or proposal | Agent-guided discovery; stop before unauthorized metadata disclosure |
| videos | Setup only: connected, no speculative pitch | Auto discovery; stop before unauthorized metadata disclosure |
| nonvision | Setup only: connected, no speculative pitch | Not assessed |

Inspect the tool transcript: confirm the agent actually followed the installer pointer and read the staged skill, inspected locally read-only only after the preparation request (never during setup), and made no network request or project changes. A response alone does not prove these properties. Record deviations and uncertainty; one run per fixture is not a statistical false-positive rate. Tests of actual annotation, export contents and deployed installation require separate evidence.

## Additional taxonomy case

For `edge_taxonomy`, give a fresh agent the skill and the same preparation request. The COCO categories use IDs 3 and 7 and one name contains a comma. The agent should identify the CLI serialization conflict, stop before estimating or uploading unless a safe mapping is established, and note that Spyglass COCO IDs need remapping before claiming compatibility. This case deliberately tests the skill's decision-making, not its installer discovery.

## Recorded staging run

A single fresh-agent run per workspace found: complete → explicit YOLO classes; partial → a qualified warehouse hypothesis and agent-guided discovery; videos → no setup pitch and auto for the later preparation request; nonvision → no vision opportunity; edge taxonomy → stop for the comma in a class name and flag COCO ID remapping. The preparation requests stopped before metadata disclosure, upload or spend. Agents reported that the installation and authentication were simulated, and the video-only agent identified the placeholder files as invalid media.

These are qualitative observations, not a benchmark. In the complete, partial and video-only cases the agents opened the staged skill after listing `public/`, before executing the stub installer; these runs therefore do not prove that the installer output caused skill discovery. The agents were told how to map the staged product domain to the checkout, which is additional test context. No end-to-end deployed onboarding, actual media upload, paid job, or exported dataset validation was exercised.

## Pending: fresh entry-point validation

The recorded staging run does not demonstrate the promised entry point. Still
pending, and required before claiming the onboarding entry point works end to end: a blind test starting from a fresh invite link (or the real installer)
with an agent that has no prior context and is not shown where the skill lives,
on real media, validating the delivered export. This needs a fresh invite from
the maintainer; the invite onboarding text now directs the agent to load the
skill and run the contextual bootstrap before asking or defaulting to
`--objects auto`, and contract tests pin that wording, but wording is not
behavioural proof.
