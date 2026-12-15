# Object extraction

Name what to find in plain words. spyglass searches each frame for those objects and labels every match.

```bash
spyglass annotate ./photos --objects "hand,screwdriver,bolt" --max-cost 1.00
```

## Write the object names

- Use short noun phrases: `hand`, `red cup`, `car tire`.
- Separate names with commas. Spaces around the commas are ignored.
- Give 1 to 10 names per job.
- Names must be distinct. `hand,hand` is rejected.
- Each name is at most 100 characters and has no control characters.

Examples that work:

```text
--objects "person"
--objects "hand,screwdriver"
--objects "traffic light,stop sign"
```

Examples that are rejected:

```text
--objects ""                 no name
--objects "a,b,c,d,e,f,g,h,i,j,k"   more than 10 names
--objects "hand,hand"        duplicate name
```

## Separate the class from the detection prompt

The class name is the label your dataset carries. What the model is asked to find can be a
different expression, one prompt per class, chosen by you:

```bash
spyglass annotate ./boards --objects "pcb,cable" \
  --prompt "pcb=green board with electronic components and copper traces" --max-cost 1.00
```

The dataset still contains the class `pcb`; the prompt actually used is recorded in
`manifest.json` and `report.json`. Without `--prompt`, the class name itself is the prompt,
and the price is identical either way. Use a visual-description prompt selectively — for a
technical or jargon class the model may miss by name — not as a blanket rewrite of every
class: on held-out images, describing every class indiscriminately made results worse, while
a description rescued classes like `pcb` that the name alone never found. spyglass does not
reformulate prompts or retry zero-detection classes automatically.

## Class IDs

The order of the names sets the class IDs in the dataset. In YOLO and YOLO-seg labels, `data.yaml` and `manifest.json`, the first name is class `0`. In COCO, `category_id` starts at `1`.

```text
--objects "hand,screwdriver"   ->  hand = 0, screwdriver = 1
```

The same order appears in `data.yaml`, in `manifest.json` under `classes`, in every label file and in the COCO `categories`.

## What is not supported

- Names are not checked against a fixed list. A name that the model does not recognize can produce no detections.
- Objects are not tracked from one frame to the next. Each frame is labeled on its own.

See [Known limitations](/docs/known-limitations).
