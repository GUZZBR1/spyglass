"""SAM 3, official implementation, image concept segmentation. No training, no changes to the model."""

import contextlib

SAM3_COMMIT = "e5c4f025d249bee7882e25251e6c331f3830d101"
CHECKPOINT_REPO = "facebook/sam3"
CHECKPOINT_REVISION = "3c879f39826c281e95690f02c7821c4de09afae7"
CHECKPOINT_FILE = "sam3.pt"


def _cpu_only():
    """The official code hard-codes "cuda" in a few places. On a machine without a GPU, redirect those
    device requests to the CPU. This changes where tensors live, not the computation, and is never used on GPU."""
    import torch
    from torch.overrides import TorchFunctionMode

    class CudaToCpu(TorchFunctionMode):
        def __torch_function__(self, func, types, args=(), kwargs=None):
            kwargs = dict(kwargs or {})
            if str(kwargs.get("device", "")).startswith("cuda"):
                kwargs["device"] = "cpu"
            if func in (torch.Tensor.cuda, torch.Tensor.pin_memory):
                return args[0]
            args = tuple("cpu" if isinstance(a, str) and a.startswith("cuda") else a for a in args)
            return func(*args, **kwargs)

    return CudaToCpu()


class Sam3:
    def __init__(self, device=None, threshold=0.5):
        import torch
        from huggingface_hub import hf_hub_download
        from sam3.model.sam3_image_processor import Sam3Processor
        from sam3.model_builder import build_sam3_image_model

        self.torch = torch
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        checkpoint = hf_hub_download(CHECKPOINT_REPO, CHECKPOINT_FILE, revision=CHECKPOINT_REVISION)
        with self._placement():
            model = build_sam3_image_model(checkpoint_path=checkpoint, load_from_HF=False, device=self.device)
            self.processor = Sam3Processor(model, device=self.device, confidence_threshold=threshold)
        self.info = {"model": "SAM 3", "code_commit": SAM3_COMMIT, "checkpoint": f"{CHECKPOINT_REPO}/{CHECKPOINT_FILE}",
                     "checkpoint_revision": CHECKPOINT_REVISION, "device": self.device, "precision": "bfloat16", "score_threshold": threshold}

    def _placement(self):
        return _cpu_only() if self.device == "cpu" else contextlib.nullcontext()

    def __call__(self, image, concepts):
        """The image embedding is computed once and reused for every concept."""
        precision = self.torch.autocast(self.device, dtype=self.torch.bfloat16)
        detections = []
        with self._placement(), precision, self.torch.inference_mode():
            state = self.processor.set_image(image)
            for class_id, concept in enumerate(concepts):
                self.processor.reset_all_prompts(state)
                output = self.processor.set_text_prompt(state=state, prompt=concept)
                for box, score, mask in zip(output["boxes"], output["scores"], output["masks"]):
                    detections.append({"class_id": class_id, "score": round(float(score.float()), 4),
                                       "box": [round(float(v), 2) for v in box.float()], "mask": mask[0].cpu().numpy()})
        return detections
