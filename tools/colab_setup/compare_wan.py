"""Write the Wan2GP task list (list of settings dicts). usage: compare_wan.py OUT.json IMG_DIR [--lora]
Wan2.2 I2V-14B int8 + lightx2v 4-step LoRA, 49 frames (~3 s @16fps), 4 steps, 2 seeds per shot, static-camera prompts."""
import sys, json
out, d = sys.argv[1], sys.argv[2]; lora = "--lora" in sys.argv
STYLE = " Keep the original hand-drawn illustration style, the same faces, the same characters, the same pose and the same composition. The camera is completely fixed."
P = {"p02": "A picture-book illustration of a girl with a pen inside a golden frame. She only blinks softly and her hair moves a tiny bit, almost still.",
     "p07": "A picture-book illustration of three girls laughing and cooking at a campfire. They move only very slightly, the flame flickers gently, almost still.",
     "p05": "A pencil picture-book illustration of eight people smiling around a round table. They move only very slightly, almost still."}
NEG = "camera movement, zoom, pan, changing face, different person, extra people, missing people, style change, photorealistic, text, watermark, flicker, blur, distorted"
L = ["Wan2.2-I2V-A14B-Seko-V1_high_noise.safetensors", "Wan2.2-I2V-A14B-Seko-V1_low_noise.safetensors"]
tasks = []
for k in ["p02", "p07", "p05"]:
    for seed in (42, 7):
        t = {"model_type": "i2v_2_2", "prompt": P[k] + STYLE, "negative_prompt": NEG, "resolution": "832x480", "video_length": 49,
             "num_inference_steps": 4, "seed": seed, "image_prompt_type": "S", "image_start": f"{d}/{k}.png", "output_filename": f"{k}_s{seed}"}
        if lora:
            t.update({"activated_loras": L, "loras_multipliers": "1;0 0;1", "guidance_scale": 1, "guidance2_scale": 1, "flow_shift": 5})
        tasks.append(t)
json.dump(tasks, open(out, "w"), indent=1)
print(len(tasks), "tasks ->", out)
