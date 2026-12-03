"""Pinned local adapters for the two taggers in the V1 spec."""

import hashlib
import json
import sys
import types
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from safetensors.torch import load_model
from torchvision.transforms import functional as VF

MODELS = {
    "pixai_v1": {
        "repo": "pixai-labs/pixai-tagger-v1.0",
        "revision": "9fe10addf9326e292da8a85a98ea74cd91b41771",
        "files": ("config.json", "tagger_pipeline.py", "model.safetensors"),
    },
    "camie_v2": {
        "repo": "Camais03/camie-tagger-v2",
        "revision": "7d40c1b85b86ab4f607b2caf26b1b50c99db743e",
        "files": ("app/utils/model_loader.py", "camie-tagger-v2-metadata.json", "camie-tagger-v2.safetensors"),
    },
}
PIXAI_THRESHOLDS = dict(general=.17, character=.27, style=.15, copyright=.24, meta=.17, rating=.41)
EXTRA_PER_CATEGORY = 8


def sha256(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def audited_module(path, module_name, *, trim_incomplete_predict=False):
    text = path.read_text(encoding="utf-8")
    if trim_incomplete_predict and text.rstrip().endswith("    def predict"):
        text = text.rstrip().removesuffix("    def predict")
    module = types.ModuleType(module_name)
    module.__file__ = str(path)
    sys.modules[module_name] = module
    exec(compile(text, path, "exec"), module.__dict__)
    return module


def taxonomy(name, root):
    if name == "pixai_v1":
        source = root / "config.json"
        config = json.loads(source.read_text())
        labels = config["tags"]
        categories = [g for g, count in config["tags_split"] for _ in range(count)]
        size = config["img_size"]
        weight = root / "model.safetensors"
        thresholds = PIXAI_THRESHOLDS
    else:
        source = root / "camie-tagger-v2-metadata.json"
        config = json.loads(source.read_text())
        dataset, model = config["dataset_info"], config["model_info"]
        mapping = dataset["tag_mapping"]
        labels = [mapping["idx_to_tag"][str(i)] for i in range(dataset["total_tags"])]
        categories = [mapping["tag_to_category"][tag] for tag in labels]
        size = model["img_size"]
        weight = root / "camie-tagger-v2.safetensors"
        thresholds = dict.fromkeys(dataset["categories"], .492)
    if len(categories) != len(labels) or set(categories) != set(thresholds):
        raise RuntimeError(f"Unexpected {name} label/category mapping")
    return config, labels, categories, size, source, weight, thresholds


def preprocess(image, name, size):
    if name == "pixai_v1":
        if image.mode != "RGB":
            canvas = Image.new("RGBA", image.size, (255, 255, 255, 255))
            canvas.alpha_composite(image.convert("RGBA"))
            image = canvas.convert("RGB")
        tensor = VF.to_tensor(image)
        height, width = tensor.shape[-2:]
        ratio = min(size / height, size / width)
        height, width = max(1, int(height * ratio)), max(1, int(width * ratio))
        tensor = VF.resize(tensor, [height, width], antialias=True)
        x, y = (size - width) // 2, (size - height) // 2
        tensor = VF.pad(tensor, [x, y, size - width - x, size - height - y], 0)
        return tensor.mul_(2).sub_(1)
    original_width, original_height = image.size
    scale = min(size / original_width, size / original_height)
    shape = (max(1, int(original_width * scale)), max(1, int(original_height * scale)))
    frame = image.convert("RGB").resize(shape, Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (size, size), (124, 116, 104))
    canvas.paste(frame, ((size - shape[0]) // 2, (size - shape[1]) // 2))
    return VF.normalize(VF.to_tensor(canvas), [.485, .456, .406], [.229, .224, .225])


class Tagger:
    def __init__(self, name, root, device, precision):
        self.name = name
        self.device = torch.device(device)
        self.precision = precision
        self.dtype = torch.float16 if precision == "fp16" else torch.float32
        layout = taxonomy(name, root)
        config, self.labels, self.categories, self.size, source, weight, self.thresholds = layout
        self.groups = {g: np.flatnonzero(np.array(self.categories) == g) for g in self.thresholds}
        if name == "pixai_v1":
            program = root / "tagger_pipeline.py"
            code = audited_module(program, "pixai_pinned")
            model = code.ViTDetCls(code.ViTDetClsConfig(**config))
        else:
            import timm

            program = root / "model_loader.py"
            code = audited_module(program, "camie_pinned", trim_incomplete_predict=True)
            info = config["model_info"]

            class OfflineCamie(code.ImageTagger):
                def _load_vit_backbone(self):
                    backbone = timm.create_model(
                        self.model_name, pretrained=False, img_size=self.img_size, num_classes=0
                    )
                    self.backbone = code.ViTWrapper(backbone)

                def _determine_backbone_dimensions(self):
                    self.backbone_dim = self.backbone.embed_dim
                    self.feature_map_size = self.img_size // self.backbone.patch_size

            model = OfflineCamie(
                len(self.labels), None, model_name=info["backbone"], num_heads=info["num_attention_heads"],
                pretrained=False, tag_context_size=info["tag_context_size"], img_size=self.size,
            )
            model._flags["model_stats"] = False
        load_model(model, str(weight), strict=True)
        if self.dtype == torch.float16:
            model.half()
        self.model = model.eval().to(self.device)
        self.manifest = {
            "repo": MODELS[name]["repo"], "revision": MODELS[name]["revision"],
            "input_resolution": self.size, "thresholds": self.thresholds,
            "native_labels": len(self.labels), "taxonomy_sha256": sha256(source),
            "weights_sha256": sha256(weight), "code_sha256": sha256(program),
            "score_semantics": "sigmoid of refined logits" if name == "camie_v2" else "sigmoid of logits",
            "preprocess": "white alpha composite, bilinear resize, zero-pad, normalize to [-1,1]"
            if name == "pixai_v1" else "RGB Lanczos resize, ImageNet-mean pad and normalize",
            "backend": "pytorch-rocm" if device.startswith("cuda") and torch.version.hip else "pytorch",
            "precision": precision, "extra_per_category": EXTRA_PER_CATEGORY,
        }

    @torch.inference_mode()
    def predict(self, inputs):
        output = self.model(torch.stack(inputs).to(self.device, dtype=self.dtype))
        if self.name == "camie_v2":
            output = output["refined_predictions"]
        probs = output.float().sigmoid().cpu().numpy()
        if probs.shape != (len(inputs), len(self.labels)):
            raise RuntimeError(f"Unexpected {self.name} output shape {probs.shape}")
        return probs

    def candidates(self, probs):
        if not np.isfinite(probs).all():
            raise ValueError("non_finite_predictions")
        main, extras = {"status": "ok"}, {}
        for category, indices in self.groups.items():
            scores = probs[indices]
            threshold = self.thresholds[category]
            order = np.argsort(-scores, kind="stable")
            passed = order if category == "rating" else order[scores[order] >= threshold]
            below = [] if category == "rating" else order[scores[order] < threshold][:EXTRA_PER_CATEGORY]
            main[category] = {self.labels[indices[i]]: round(float(scores[i]), 6) for i in passed}
            if len(below):
                extras[category] = {self.labels[indices[i]]: round(float(scores[i]), 6) for i in below}
        main["extra_candidates"] = extras
        return main
