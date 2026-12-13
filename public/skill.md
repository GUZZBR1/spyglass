---
name: spyglass
description: Turn images or videos into annotated computer vision datasets (boxes and masks) by naming the objects to find. Use when the user wants to label, annotate or segment their own media.
---

# Spyglass

Install (Node.js 20+): `npm install -g @spyglass-ai/cli`. If that fails with EEXIST, an old tarball install owns the executable: run `npm uninstall -g @spyglass/cli` first, then install again. Sign-in is kept. Docs: https://spyglass-roan.vercel.app/docs.md

1. Check access: `spyglass whoami --json`. Exit 3 means not logged in: ask the user for their invite link and run
   `spyglass join "<link>"`. Without a link they cannot use Spyglass; do not invent one.
2. Agree on the object names (short noun phrases) and format: `coco`, `yolo` (boxes) or `yolo-seg` (polygons).
3. `spyglass estimate <input> --objects "a,b" --frames N --json`. This uploads nothing.
4. **Ask the user before `annotate`.** Say which files will be uploaded and the most credits it can use. Uploading
   private data and spending credits both need their yes. Pass that number as `--max-credits`; never raise it on your own.
5. `spyglass annotate <input> --objects "a,b" --format coco --max-credits N --output ./dataset --json`
6. Read `report.json` and report the counts and failures honestly. Annotations are model output, not reviewed;
   no detection does not prove the object is absent.

If it exits 5 or is interrupted, use `spyglass download <job> --output ./dataset`. Do not start a new job.
