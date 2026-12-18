"""Subprocess entry point: runs DocEnTr over 256x256 tiles. The parent never
imports torch; this process can be killed to cancel."""
import math
import os
import sys

SPLIT = 256
PATCH = 8
SETTINGS = {
    "base": dict(layers=6, heads=8, dim=768),
    "tiny": dict(layers=1, heads=2, dim=32),   # tests only (PALIMPSEST_TINY_MODEL)
}


def _build(torch, checkpoint, device, tiny: bool):
    from vit_pytorch import ViT

    from .third_party.docentr.binae import BinModel

    s = SETTINGS["tiny" if tiny else "base"]
    vit = ViT(image_size=(SPLIT, SPLIT), patch_size=PATCH, num_classes=10 if tiny else 1000,
              dim=s["dim"], depth=s["layers"], heads=s["heads"], mlp_dim=64 if tiny else 2048)
    model = BinModel(encoder=vit, decoder_dim=s["dim"],
                     decoder_depth=s["layers"], decoder_heads=s["heads"])
    if not tiny:
        model.load_state_dict(torch.load(checkpoint, map_location="cpu"))
    return model.to(device).eval()


def run(params: dict, conn) -> None:
    try:
        if params.get("pack_dir"):
            sys.path.insert(0, str(params["pack_dir"]))   # external torch ("neural pack")
        import numpy as np
        try:
            import torch
            from einops import rearrange
        except ImportError as e:
            raise ImportError(f"{e}. The neural pack is missing or incomplete "
                              f"(looked in {params.get('pack_dir') or 'the Python environment'})") from None

        device = params["device"]
        if device == "mps" and not torch.backends.mps.is_available():
            device = "cpu"
        tiny = bool(os.environ.get("PALIMPSEST_TINY_MODEL"))
        model = _build(torch, params["checkpoint"], torch.device(device), tiny)

        # Official checkpoints expect BGR pixels normalised with RGB constants
        # (see DocEnTR demo.ipynb): do NOT convert colour order.
        img = np.load(params["input"])
        h0, w0 = img.shape[:2]
        h, w = math.ceil(h0 / SPLIT) * SPLIT, math.ceil(w0 / SPLIT) * SPLIT
        padded = np.full((h, w, 3), 255, np.uint8)
        padded[:h0, :w0] = img
        mean = torch.tensor([0.485, 0.456, 0.406])
        std = torch.tensor([0.229, 0.224, 0.225])
        raw = np.zeros((h, w), np.float32)
        coords = [(y, x) for y in range(0, h, SPLIT) for x in range(0, w, SPLIT)]
        batch = max(1, int(params["batch"]))

        with torch.no_grad():
            for i in range(0, len(coords), batch):
                group = coords[i:i + batch]
                tiles = np.stack([padded[y:y + SPLIT, x:x + SPLIT] for y, x in group])
                x_in = ((torch.from_numpy(tiles).float() / 255 - mean) / std).permute(0, 3, 1, 2)
                x_in = x_in.to(device)
                _, _, pred = model(x_in, torch.rand_like(x_in))
                pred = rearrange(pred, "b (h w) (p1 p2 c) -> b (h p1) (w p2) c",
                                 p1=PATCH, p2=PATCH, h=SPLIT // PATCH, c=3).cpu()
                pred = (pred * std + mean).clamp(0, 1).mean(dim=-1).numpy()
                for (y, x), tile in zip(group, pred):
                    raw[y:y + SPLIT, x:x + SPLIT] = tile
                conn.send(("progress", min(1.0, (i + len(group)) / len(coords))))
                if os.environ.get("PALIMPSEST_TEST_CRASH"):
                    os._exit(3)
        np.save(params["output"], raw[:h0, :w0])
        conn.send(("done", params["output"]))
    except BaseException as e:  # report, never hang the parent
        try:
            conn.send(("error", f"{type(e).__name__}: {e}"))
        except Exception:
            pass
