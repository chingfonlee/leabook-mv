"""Split one illustration into fg / mid / bg layers. usage: layers_test.py IMG OUT_DIR

1. Depth Anything V2 Small -> relative depth (bigger = closer).
2. SAM2.1 hiera-large automatic masks; each mask gets its median depth.
3. Masks are sorted into fg / mid / bg by depth terciles of the whole image; larger masks are painted first so
   small closer masks win where they overlap.
4. LaMa fills the bg layer where fg+mid were (mask dilated a few px).
"""
import sys, time
from pathlib import Path
import numpy as np, torch, cv2
from PIL import Image

img_path, out = sys.argv[1], Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
img = Image.open(img_path).convert("RGB"); rgb = np.array(img); H, W = rgb.shape[:2]
dev = "cuda"

t = time.time()
from transformers import pipeline
depth = pipeline("depth-estimation", model="depth-anything/Depth-Anything-V2-Small-hf", device=0)(img)["predicted_depth"]
depth = torch.nn.functional.interpolate(depth[None] if depth.dim() == 3 else depth[None, None], size=(H, W), mode="bicubic")[0, 0].cpu().numpy()
depth = (depth - depth.min()) / (np.ptp(depth) + 1e-6)
Image.fromarray((depth * 255).astype(np.uint8)).save(out / "depth.png")
print(f"depth {time.time()-t:.1f}s", flush=True)

t = time.time()
from sam2.automatic_mask_generator import SAM2AutomaticMaskGenerator
gen = SAM2AutomaticMaskGenerator.from_pretrained("facebook/sam2.1-hiera-large", device=dev, points_per_side=32,
                                                 pred_iou_thresh=0.8, stability_score_thresh=0.9, min_mask_region_area=200)
with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16):
    masks = gen.generate(rgb)
print(f"sam2 {len(masks)} masks {time.time()-t:.1f}s", flush=True)

q1, q2 = np.quantile(depth, [1 / 3, 2 / 3])
label = np.zeros((H, W), np.uint8)        # 0 bg, 1 mid, 2 fg
for m in sorted(masks, key=lambda m: -m["area"]):
    seg = m["segmentation"]
    if seg.sum() > 0.6 * H * W:            # skip "whole image" masks
        continue
    d = float(np.median(depth[seg]))
    label[seg] = 2 if d >= q2 else (1 if d >= q1 else 0)

def rgba(mask):
    a = np.where(mask, 255, 0).astype(np.uint8)
    return Image.fromarray(np.dstack([rgb, a]))

rgba(label == 2).save(out / "layer_fg.png")
rgba(label == 1).save(out / "layer_mid.png")
Image.fromarray(rgb).save(out / "layer_bg_raw.png")

t = time.time()
from simple_lama_inpainting import SimpleLama
hole = cv2.dilate((label > 0).astype(np.uint8) * 255, np.ones((15, 15), np.uint8))
bg = SimpleLama()(img, Image.fromarray(hole))
bg = bg.crop((0, 0, W, H))
bg.save(out / "layer_bg.png")
Image.fromarray(hole).save(out / "bg_hole_mask.png")
print(f"lama {time.time()-t:.1f}s", flush=True)

colors = np.array([[60, 60, 200], [60, 200, 60], [220, 60, 60]], np.uint8)
over = (0.5 * rgb + 0.5 * colors[label]).astype(np.uint8)
row = np.concatenate([rgb, over, np.array(bg.convert("RGB"))], axis=1)
Image.fromarray(row).save(out / "preview.png")
print("LAYERS_OK", {k: int((label == v).sum()) for k, v in (("bg", 0), ("mid", 1), ("fg", 2))})
