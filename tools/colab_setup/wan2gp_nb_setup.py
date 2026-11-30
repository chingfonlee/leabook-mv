"""Run the install cells of Square-Zero-Labs/Wan2GP-on-Colab (pinned commit) headlessly, in this Python (system).

Cells used: 1 GPU check, 2 paths (no Google Drive), 4 system deps + ffmpeg, 5 torch 2.10 cu128 + requirements, 5b Agg.
Cell 3 (clone/pull) is skipped: wan2gp.sh clones Wan2GP itself at a pinned commit and links ckpts/loras/outputs.
Cell 6 (Gradio --share) is never run.  usage: python wan2gp_nb_setup.py NOTEBOOK.ipynb
"""
import json, sys

nb = json.load(open(sys.argv[1], encoding="utf-8"))
code = [("".join(c["source"])) for c in nb["cells"] if c["cell_type"] == "code"]
assert len(code) == 7 and "'clone'" in code[2] and "--share" in code[6], "notebook layout changed; review it"
ns = {"__name__": "__nb__"}
for i in (0, 1, 3, 4, 5):
    print(f"===== notebook code cell {i}", flush=True)
    exec(compile(code[i], f"nb_cell_{i}", "exec"), ns)
print("NB_SETUP_OK FFMPEG_BINARY=" + ns["os"].environ.get("FFMPEG_BINARY", ""))
