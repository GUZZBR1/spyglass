"""Concept-batching A/B round 2: explain the numeric divergence. Costs money.

Run from engine/ on a machine with Modal auth:

    modal run bench_concept_batch_round2_modal.py \
        --out ../benchmarks/results/YYYY-MM-DD-concept-batch-ab-round2.json

Round 1 (2026-12-14, benchmarks/results/2026-12-14-concept-batch-ab.json)
measured a real speedup (1.25x at 5 concepts, 1.44x at 10, 0.97x at 2)
but the pre-declared equivalence gate failed at 5/10 concepts: 3-6
threshold flips per 12k-24k queries, concentrated in dense scenes, with
per-query score outliers up to 0.67 against a mass diff mean <= 0.0008.
Lucas's three hypotheses, all investigated here in one L4 session (same
hardware/environment as round 1 — switching GPU would confound numerics):

H1 benchmark pairing error: detections matched by class + mask IoU
   (greedy) instead of output order, where one flip shifted every later
   pair. Exact per-query pairing is kept alongside: class+IoU judges the
   delivered output and can hide internal divergence; per-query finds it.
H2 bf16 instability: serial vs batched with autocast off (fp32) on the 6
   dense scenes at N=10, where the divergence lives. Outliers vanishing
   or shrinking orders of magnitude => numerics; persisting => compute.
H3 real computational difference: intermediate grounding-head activations
   serial vs batched on the dense scenes (hooks on encoder/decoder/
   dot-product/segmentation/presence modules discovered by name at
   runtime, plus the forward_grounding outputs per query), locating the
   first stage where divergence appears and its magnitude.

Gate declared before running (bench_concept_batch_analysis.GATE2):
unmatched rate <= 0.5% of serial detections, matched min mask IoU
>= 0.99, matched max score diff <= 0.01, flips <= 5 per 10k queries;
H2 confirmed clean only if fp32 max per-query score diff <= 0.01 on the
dense subset (>= 10x shrink vs bf16 without reaching 0.01 = numerics
contributing, residual unexplained). No threshold moves after results.

Also timed: N=3/4 (the adaptive-strategy gap: serial 1-2, batched 5-10,
3-4 unmeasured) and N=5/10 reconfirmed, one round over the same
30-image pool as round 1. Expected billed time ~200-260 s (load ~21 s +
fetch ~5 s + timed rounds ~105 s + score capture ~26 s + hooks ~15 s +
fp32 dense subset + 30 s scaledown), roughly US$ 0.06-0.08 at Dec 2026
list prices — inside the ~US$ 0.155 left in the post-#32 budget, under
the ~US$ 0.10 Lucas authorised for this round. Guards mirror
modal_app.py: one GPU, none kept warm, 30 s idle, no retries.
"""

import contextlib
import json
import time
from datetime import date
from pathlib import Path

import modal

from bench_concept_batch_analysis import (GATE2, RATE_USD_PER_SECOND, band_analysis,
                                          gate2_passed, match_detections,
                                          summarize_latencies)
from bench_concept_batch_modal import CONCEPTS, DENSE_IMAGES, load_pool
from modal_app import GPU, weights
from modal_app import image as _image

image = _image.add_local_python_source(
    "modal_app", "bench_concept_batch_modal", "bench_concept_batch_analysis",
    "bench_concept_batch_round2_modal")
app = modal.App("spyglass-concept-batch-benchmark", image=image)

TIMED_COUNTS = (3, 4, 5, 10)
BAND_COUNTS = (5, 10)  # per-query score capture subset, as round 1
CAPTURE_IMAGES = 12
HOOK_NAME_PARTS = ("encoder", "decoder", "dot_product", "segmentation",
                   "presence", "grounding")
MAX_ACTIVATION_ELEMENTS = 100_000  # stride-sample larger tensors for diffing


@app.cls(gpu=GPU, cpu=8, volumes={"/weights": weights},
         secrets=[modal.Secret.from_name("huggingface-secret")],
         min_containers=0, max_containers=1, scaledown_window=30, timeout=20 * 60, retries=0)
class Bench:
    @modal.enter()
    def load(self):
        from spyglass_engine.model import Sam3

        started = time.monotonic()
        self.model = Sam3()
        self.load_seconds = round(time.monotonic() - started, 2)
        weights.commit()

    @modal.method()
    def run(self, variants=24, focus=False):
        import torch

        self.torch = torch
        started = time.monotonic()
        images, dense_meta = load_pool(variants)
        fetch_seconds = round(time.monotonic() - started, 2)
        dense_start = variants
        dense = images[dense_start:]
        capture_subset = images[:CAPTURE_IMAGES - DENSE_IMAGES] + dense
        billed = self.load_seconds + fetch_seconds + 30  # scaledown

        per_count = {}
        for count in (() if focus else TIMED_COUNTS):
            concepts = CONCEPTS[:count]
            for chunk in (1, None):  # warmup per arm shape, fills text cache
                self.model.concept_batch = chunk
                for img in images[:2]:
                    self.model(img, concepts)
            arms, detections = {}, {}
            for name, chunk in (("serial", 1), ("batched", None)):
                started = time.monotonic()
                latencies, out = [], []
                self.model.concept_batch = chunk
                torch.cuda.reset_peak_memory_stats()
                for img in images:
                    torch.cuda.synchronize()
                    frame_started = time.monotonic()
                    out.append(self.model(img, concepts))
                    torch.cuda.synchronize()
                    latencies.append((time.monotonic() - frame_started) * 1000)
                billed += time.monotonic() - started
                arms[name] = {
                    "chunk": chunk,
                    "latency_per_frame": summarize_latencies(latencies),
                    "peak_vram_bytes": torch.cuda.max_memory_allocated(),
                }
                detections[name] = out
            matched = match_detections(detections["serial"], detections["batched"])
            entry = {
                "concepts": concepts,
                "arms": arms,
                "speedup_mean": round(
                    arms["serial"]["latency_per_frame"]["mean_ms"]
                    / arms["batched"]["latency_per_frame"]["mean_ms"], 3),
                "matched_equivalence": matched,
                "matched_equivalence_dense_scenes": match_detections(
                    detections["serial"][dense_start:],
                    detections["batched"][dense_start:]),
            }
            if count in BAND_COUNTS:
                started = time.monotonic()
                band = band_analysis(
                    self.capture_scores(concepts, 1, capture_subset),
                    self.capture_scores(concepts, None, capture_subset))
                billed += time.monotonic() - started
                entry["threshold_band"] = band
                entry["gate2"] = gate2_passed(matched, band)
            per_count[str(count)] = entry

        started = time.monotonic()
        activations = self.activation_diff(dense, CONCEPTS[:10])
        billed += time.monotonic() - started

        started = time.monotonic()
        fp32 = self.fp32_dense(dense, CONCEPTS[:10])
        billed += time.monotonic() - started

        return {
            "operation": "concept_batch_ab_round2",
            "measured": date.today().isoformat(),
            "code": "perf/concept-batch (SPYGLASS_CONCEPT_BATCH, stacked on PR #36)",
            "environment": {"provider": "modal", "gpu": torch.cuda.get_device_name(),
                            "cpu": 8, "model": "SAM 3 (official, bf16 autocast; "
                            "fp32 arm autocast off)"},
            "workload": f"same pool as round 1: {variants} variants of COCO val2017 "
                        f"000000039769 plus {DENSE_IMAGES} densest val2017 images; "
                        f"timed N={list(TIMED_COUNTS)} one round serial vs batched; "
                        "per-query band capture N=5/10 on 12 images; activation diff "
                        "and fp32 arms on the 6 dense scenes at N=10",
            "metrics": {
                "load_seconds": self.load_seconds,
                "fetch_seconds": fetch_seconds,
                "dense_images": dense_meta,
                "gate2_declared_before_running": GATE2,
                "per_concept_count": per_count,
                "h3_activation_diff_dense_n10": activations,
                "h2_fp32_dense_n10": fp32,
                "billed_seconds_estimate": round(billed, 1),
                "cost_usd_estimate": round(billed * RATE_USD_PER_SECOND, 3),
                "cost_basis": "Modal list prices Dec 2026 (benchmarks/latest.json); "
                              "load, fetch, timed rounds, capture, hooks, fp32 arm and "
                              "30 s scaledown; warmup excluded; memory not included; "
                              "estimate, not an invoice",
            },
            "caveats": "One source image's variants plus 6 dense images, as round 1. "
                       "Activation tensors above 100k elements are stride-sampled "
                       "before diffing. fp32 arm disables autocast (and casts "
                       "weights if they load in bf16, recorded in the record); "
                       "attention may fall back to math kernels there — timing of "
                       "that arm is not a production figure, only its divergence is. "
                       "20-concept cost remains a projection, not measured here.",
        }

    def capture_scores(self, concepts, chunk, subset):
        """Query probs per (image, concept), captured pre-threshold."""
        self.model.concept_batch = chunk
        captured = []
        original = self.model._detections

        def recording(class_id, probs, boxes, masks, width, height):
            captured.append([round(float(p), 6) for p in probs.float().cpu()])
            return original(class_id, probs, boxes, masks, width, height)

        self.model._detections = recording
        try:
            for img in subset:
                self.model(img, concepts)
        finally:
            self.model._detections = original
        return captured

    def activation_diff(self, dense, concepts):
        """H3: first grounding-head stage where serial/batched diverge.

        Hooks modules whose names match HOOK_NAME_PARTS (discovered at
        runtime, names recorded), captures the first tensor of each call's
        output, and diffs serial (batch 1 per concept) against batched
        (batch N, sliced per concept) on the same images. Also diffs the
        forward_grounding outputs per query. Descriptive, no gate: the
        question is where divergence starts and how big it is there.
        """
        torch = self.torch
        inner = self.model.processor.model
        # Grounding head only: round 2's first run hooked the first 40
        # name matches, which were all language-backbone modules that
        # never fire on a text-cache hit. Exclude the backbone towers.
        hooked = [(name, module) for name, module in inner.named_modules()
                  if name and not name.startswith("backbone")
                  and any(part in name for part in HOOK_NAME_PARTS)]
        hooked = hooked[:60]
        captured = {}

        def make_hook(name):
            def hook(module, inputs, output):
                tensor = _first_tensor(output)
                if tensor is not None:
                    captured.setdefault(name, []).append(_sample(tensor))
            return hook

        handles = [module.register_forward_hook(make_hook(name))
                   for name, module in hooked]
        grounding_outputs = []
        original_grounding = self.model._forward_grounding

        def recording_grounding(**kwargs):
            output = original_grounding(**kwargs)
            grounding_outputs.append({
                key: _sample(output[key]) for key in
                ("pred_logits", "presence_logit_dec", "pred_boxes", "pred_masks")
                if key in output})
            return output

        self.model._forward_grounding = recording_grounding
        per_module = {}
        try:
            for img in dense:
                captured.clear()
                grounding_outputs.clear()
                self.model.concept_batch = 1
                self.model(img, concepts)
                serial_acts = {k: list(v) for k, v in captured.items()}
                serial_out = list(grounding_outputs)
                captured.clear()
                grounding_outputs.clear()
                self.model.concept_batch = None
                self.model(img, concepts)
                batched_acts = {k: list(v) for k, v in captured.items()}
                batched_out = list(grounding_outputs)
                _diff_calls(per_module, "forward_grounding_output",
                            serial_out, batched_out, len(concepts), torch)
                for name in sorted(set(serial_acts) | set(batched_acts)):
                    _diff_calls(per_module, name, serial_acts.get(name, []),
                                batched_acts.get(name, []), len(concepts), torch)
        except Exception as error:  # hooks must not sink the whole round
            return {"error": f"{type(error).__name__}: {error}",
                    "hooked_modules": [name for name, _ in hooked]}
        finally:
            for handle in handles:
                handle.remove()
            self.model._forward_grounding = original_grounding
        for stats in per_module.values():
            stats["max_abs_diff"] = round(stats["max_abs_diff"], 8)
            stats.pop("mean_abs_diff_sum", None)
        return {"hooked_modules": [name for name, _ in hooked],
                "top_level_modules": [name for name, _ in inner.named_children()],
                "per_stage": per_module}

    def fp32_dense(self, dense, concepts):
        """H2: serial vs batched in fp32 on the dense scenes, N=10.

        Autocast off via monkeypatch (Sam3.__call__ hardcodes bf16
        autocast; production code stays untouched), text cache cleared so
        language encodings are fp32 too, weights cast to fp32 if they
        loaded in bf16 (recorded; cast back afterwards — bf16->fp32->bf16
        is exact for representable values). Failure is recorded, not fatal:
        fp32 attention may hit kernels that only exist for half precision.
        """
        torch = self.torch
        inner = self.model.processor.model
        param = next(inner.parameters())
        weight_dtype = str(param.dtype)
        cast = param.dtype != torch.float32
        original_autocast = torch.autocast
        original_amp_autocast = torch.amp.autocast
        try:
            # Params load fp32 but some buffers/submodules sit in bf16
            # (first run: "mat1 and mat2 must have the same dtype, BFloat16
            # and Float"); float() casts params and buffers alike. This
            # arm runs last, so no restore is needed afterwards.
            inner.float()
            torch.autocast = lambda *a, **k: contextlib.nullcontext()
            torch.amp.autocast = lambda *a, **k: contextlib.nullcontext()
            self.model._language.clear()
            self.model._find_stages = {}
            self.model._dummy_prompt = None
            started = time.monotonic()
            serial_scores = self.capture_scores(concepts, 1, dense)
            serial_seconds = time.monotonic() - started
            started = time.monotonic()
            batched_scores = self.capture_scores(concepts, None, dense)
            batched_seconds = time.monotonic() - started
            band = band_analysis(serial_scores, batched_scores)
            return {
                "weight_dtype_loaded": weight_dtype,
                "weights_cast_to_fp32": cast,
                "serial_seconds_dense6": round(serial_seconds, 2),
                "batched_seconds_dense6": round(batched_seconds, 2),
                "threshold_band": band,
                "gate2_fp32_max_score_diff": GATE2["fp32_max_score_diff"],
                "fp32_clean": band["score_diff_max"] is not None
                and band["score_diff_max"] <= GATE2["fp32_max_score_diff"],
            }
        except Exception as error:
            import traceback

            return {"weight_dtype_loaded": weight_dtype,
                    "weights_cast_to_fp32": cast,
                    "error": f"{type(error).__name__}: {error}",
                    "traceback_tail": traceback.format_exc()[-1500:]}
        finally:
            torch.autocast = original_autocast
            torch.amp.autocast = original_amp_autocast
            self.model._language.clear()  # drop fp32 text encodings


def _first_tensor(output):
    import torch

    if isinstance(output, torch.Tensor):
        return output
    if isinstance(output, (list, tuple)):
        for item in output:
            tensor = _first_tensor(item)
            if tensor is not None:
                return tensor
    if isinstance(output, dict):
        for item in output.values():
            tensor = _first_tensor(item)
            if tensor is not None:
                return tensor
    return None


def _sample(tensor):
    """Detached float32 CPU copy, stride-sampled past the element cap."""
    flat = tensor.detach().float().cpu()
    if flat.numel() > MAX_ACTIVATION_ELEMENTS:
        step = flat.numel() // MAX_ACTIVATION_ELEMENTS + 1
        flat = flat.reshape(-1)[::step]
        return {"shape": list(tensor.shape), "sampled": True, "values": flat}
    return {"shape": list(tensor.shape), "sampled": False, "values": flat}


def _diff_calls(per_module, name, serial_calls, batched_calls, concepts, torch):
    """Diff k-th serial calls (one per concept) vs the batched call.

    Serial makes `concepts` grounding passes per image, batched one; a
    hooked module may fire several times per pass. Calls align by
    position within the pass when counts divide evenly. Batched tensors
    are sliced per concept along whichever axis has size == concepts
    (batch-first or seq-first); unsliceable shapes are counted, not faked.
    """
    stats = per_module.setdefault(name, {
        "comparisons": 0, "unsliceable": 0, "max_abs_diff": 0.0,
        "mean_abs_diff_sum": 0.0, "serial_max_abs": 0.0, "shapes": []})
    if not serial_calls or not batched_calls:
        stats["unsliceable"] += 1
        return
    per_pass = len(serial_calls) // concepts
    if per_pass == 0 or len(batched_calls) != per_pass:
        stats["unsliceable"] += 1
        return
    for position in range(per_pass):
        batched = batched_calls[position]
        if isinstance(batched, dict) and "values" not in batched:
            for key, value in batched.items():  # forward_grounding outputs
                _diff_calls(per_module, f"{name}.{key}",
                            [call[key] for call in serial_calls
                             if isinstance(call, dict) and key in call],
                            [value], concepts, torch)
            continue
        for concept in range(concepts):
            serial = serial_calls[concept * per_pass + position]
            sliced = _slice_concept(batched, concept, concepts)
            serial_values = serial["values"].squeeze()
            if sliced is not None:
                sliced = sliced.squeeze()
                if sliced.shape != serial_values.shape \
                        and sliced.numel() == serial_values.numel():
                    sliced = sliced.reshape(serial_values.shape)
            if sliced is None or serial_values.shape != sliced.shape:
                stats["unsliceable"] += 1
                continue
            diff = (serial_values - sliced).abs()
            stats["comparisons"] += 1
            stats["max_abs_diff"] = max(stats["max_abs_diff"], float(diff.max()))
            stats["mean_abs_diff_sum"] += float(diff.mean())
            stats["serial_max_abs"] = max(
                stats["serial_max_abs"], float(serial["values"].abs().max()))
            shape = str(serial["shape"])
            if shape not in stats["shapes"]:
                stats["shapes"].append(shape)
    if stats["comparisons"]:
        stats["mean_abs_diff"] = round(
            stats["mean_abs_diff_sum"] / stats["comparisons"], 8)
        stats["relative_max"] = round(
            stats["max_abs_diff"] / stats["serial_max_abs"], 8) \
            if stats["serial_max_abs"] else None


def _slice_concept(batched, concept, concepts):
    """Concept slice of a batched activation, sampled like _sample did."""
    values = batched["values"]
    shape = batched["shape"]
    if batched["sampled"]:
        return None  # stride sampling breaks per-concept alignment
    for axis, size in enumerate(shape):
        if size == concepts:
            return values.select(axis, concept)
    return None


@app.local_entrypoint()
def main(out: str = "", variants: int = 24, focus: bool = False):
    if not out:
        raise SystemExit("--out is required: results land in benchmarks/results/, never just stdout")
    record = Bench().run.remote(variants, focus)
    Path(out).write_text(json.dumps(record, indent=2) + "\n")
    print(json.dumps(record, indent=2))
