mkdir -p /content/seko; cd /content
uvx --from "huggingface_hub[hf_xet]" hf download lightx2v/Wan2.2-Lightning --local-dir /content/seko "Wan2.2-I2V-A14B-4steps-lora-rank64-Seko-V1/high_noise_model.safetensors" "Wan2.2-I2V-A14B-4steps-lora-rank64-Seko-V1/low_noise_model.safetensors" 2>&1 | tail -2
python3 - <<'PY'
from safetensors import safe_open
import glob
for f in sorted(glob.glob("/content/seko/*/*.safetensors")) + glob.glob("/content/Wan2GP-data/loras/wan/*1022.safetensors"):
    k = list(safe_open(f, "pt").keys()); print(f.split("/")[-1], len(k), k[0], sorted({x.rsplit(".", 1)[-1] for x in k}), [x for x in k if "diff" in x][:1])
PY
sha256sum /content/seko/*/*.safetensors
