#!/usr/bin/env bash
# Wan2.2 I2V-14B (Apache 2.0) through Wan2GP on Colab L4, system Python (torch 2.10 cu128), int8 only, headless.
#   WAN2GP_COMMIT=<hash> bash wan2gp.sh install   # clone (pinned if given) + notebook install cells
#   bash wan2gp.sh models                        # int8 weights from HF straight into ckpts (run parallel to install)
#   bash wan2gp.sh test IMG [FRAMES] [STEPS]     # --dry-run, force int8 in wgp_config.json, 480p ~2 s clip
NAME=wan2gp; . "$(dirname "$0")/common.sh"
W=/content/Wan2GP; DATA=/content/Wan2GP-data; CK=$DATA/ckpts
NB_COMMIT=283d0014cbdfd9790668312847d3bc0badaafcd6      # Square-Zero-Labs/Wan2GP-on-Colab, 2026-11-25
export HF_XET_HIGH_PERFORMANCE=1
case "${1:-install}" in
install)
  t=$(date +%s)
  [ -d $W ] || git clone -q https://github.com/deepbeepmeep/Wan2GP $W || fail "clone"
  [ -n "${WAN2GP_COMMIT:-}" ] && { git -C $W fetch -q origin "$WAN2GP_COMMIT" 2>/dev/null; git -C $W checkout -q "$WAN2GP_COMMIT" || fail "checkout $WAN2GP_COMMIT"; }
  rep wan2gp_commit "$(git -C $W rev-parse HEAD)"; rep wan2gp_commit_date "$(git -C $W log -1 --format=%cI)"
  mkdir -p $CK $DATA/loras $DATA/outputs
  for d in ckpts loras outputs; do [ -L $W/$d ] || ln -s $DATA/$d $W/$d; done
  curl -sfL https://raw.githubusercontent.com/Square-Zero-Labs/Wan2GP-on-Colab/$NB_COMMIT/wan2gp-google-colab.ipynb -o $OUT/notebook.ipynb || fail "notebook download"
  rep notebook_commit $NB_COMMIT
  python3 -c "import torch;print('colab torch before', torch.__version__)"
  # Pin torch 2.10 cu128 (plan 4b). The notebook keeps any torch >=2.7 except 2.8/2.9, so on a stock VM it would
  # otherwise keep Colab's own build (2.14.1+cu130 on 2026-11-25); pinning first makes every run identical.
  python3 -c "import torch,sys;sys.exit(0 if torch.__version__.startswith('2.10.0') else 1)" 2>/dev/null ||     uv pip install --system -q torch==2.10.0 torchvision==0.25.0 torchaudio==2.10.0 --index-url https://download.pytorch.org/whl/cu128 || fail "torch 2.10"
  (cd /content && python3 -u -X utf8 "$(dirname "$0")/wan2gp_nb_setup.py" $OUT/notebook.ipynb) || fail "notebook install cells"
  rep install_sec "$(since $t)"
  rep torch "$(python3 -c 'import torch;print(torch.__version__)')"
  done_ok ;;
models)
  t=$(date +%s); mkdir -p $CK
  HF="uvx --from huggingface_hub[hf_xet] hf"; set -f
  $HF download DeepBeepMeep/Wan2.2 --local-dir $CK \
      wan2.2_image2video_14B_high_quanto_mbf16_int8.safetensors wan2.2_image2video_14B_low_quanto_mbf16_int8.safetensors || fail "Wan2.2 int8 experts"
  # i2v 14B uses the Wan2.1 VAE + UMT5-XXL int8 from DeepBeepMeep/Wan2.1 (Wan2.2_VAE is only for the 5B TI2V model)
  $HF download DeepBeepMeep/Wan2.1 --local-dir $CK Wan2.1_VAE.safetensors \
      umt5-xxl/models_t5_umt5-xxl-enc-quanto_int8.safetensors umt5-xxl/special_tokens_map.json umt5-xxl/spiece.model \
      umt5-xxl/tokenizer.json umt5-xxl/tokenizer_config.json || fail "UMT5 int8 / VAE"
  rep models_sec "$(since $t)"; rep models_size "$(size $CK)"
  ls -la $CK $CK/umt5-xxl
  done_ok ;;
lora)  # official lightx2v Wan2.2 I2V Lightning (Apache-2.0) -> loras/wan (i2v_2_2 shares the t2v 'wan' lora dir)
  t=$(date +%s); mkdir -p $DATA/loras/wan; set -f
  uvx --from huggingface_hub[hf_xet] hf download lightx2v/Wan2.2-Distill-Loras --local-dir $DATA/loras/wan       wan2.2_i2v_A14b_high_noise_lora_rank64_lightx2v_4step_1022.safetensors wan2.2_i2v_A14b_low_noise_lora_rank64_lightx2v_4step_1022.safetensors || fail "lora download"
  set +f; (cd $DATA/loras/wan && sha256sum wan2.2_i2v_A14b_*_1022.safetensors | tee $OUT/lora_sha256.txt)
  grep -q 887c3bdeb74e83859c920438e16ca31f39ab18ce189abc5f0e36f8348c5bbb19 $OUT/lora_sha256.txt || fail "lora sha high"
  grep -q 8833bd4fd7c8eabebf0bc8ee5cfaf47f4f310ce116928a02c1adf8941dd4b0f1 $OUT/lora_sha256.txt || fail "lora sha low"
  rep lora_sec "$(since $t)"; done_ok ;;
test)
  IMG=${2:-/content/test/test.png}; FRAMES=${3:-33}; STEPS=${4:-20}
  [ -d $W/ffmpeg_bins ] && export PATH=$W/ffmpeg_bins:$PATH
  export WAN_CACHE_DIR=$DATA/cache HF_HOME=$DATA/cache/huggingface TORCH_HOME=$DATA/cache/torch
  LORAJ=""; [ "${LORA:-0}" = 1 ] && LORAJ=', "activated_loras": ["wan2.2_i2v_A14b_high_noise_lora_rank64_lightx2v_4step_1022.safetensors", "wan2.2_i2v_A14b_low_noise_lora_rank64_lightx2v_4step_1022.safetensors"], "loras_multipliers": "1;0 0;1", "guidance_scale": 1, "guidance2_scale": 1, "flow_shift": 5'
  cat > $OUT/settings.json <<EOF
{"model_type": "i2v_2_2", "prompt": "A gentle picture-book illustration comes alive: the girl smiles softly, the children around her move slightly, a butterfly flutters, subtle slow camera push-in, hand-drawn pencil style preserved.",
 "negative_prompt": "text, watermark, distorted face, extra limbs, flicker, photorealistic",
 "resolution": "832x480", "video_length": $FRAMES, "num_inference_steps": $STEPS, "seed": 42,
 "image_prompt_type": "S", "image_start": "$IMG"$LORAJ}
EOF
  cd $W
  t=$(date +%s)
  python3 -u wgp.py --process $OUT/settings.json --dry-run > $OUT/dry_run.txt 2>&1; rc=$?
  cat $OUT/dry_run.txt | tail -20; rep dry_run_rc $rc; rep dry_run_sec "$(since $t)"
  [ $rc -eq 0 ] || fail "dry-run"
  python3 - <<'EOF' || fail "wgp_config int8"
import json, pathlib
p = pathlib.Path("wgp_config.json"); c = json.loads(p.read_text()) if p.exists() else {}
c["transformer_quantization"] = "int8"; c["text_encoder_quantization"] = "int8"
if not p.exists(): print("WARN wgp_config.json did not exist after dry-run; writing partial config")
p.write_text(json.dumps(c, indent=4)); print("wgp_config:", {k: c[k] for k in ("transformer_quantization", "text_encoder_quantization")})
EOF
  cp wgp_config.json $OUT/
  t=$(date +%s)
  python3 -u wgp.py --process $OUT/settings.json --output-dir $OUT/video || fail "generation"
  rep gen_sec "$(since $t)"; rep frames $FRAMES; rep steps $STEPS
  rep ckpts_after_run "$(ls $CK | tr '\n' ' ')"; rep ckpts_size_after_run "$(size $CK)"
  [ -n "$(find $OUT/video -name '*.mp4' | head -1)" ] || fail "no mp4"
  done_ok ;;
compare)  # compare dry|run IMG_DIR : 6 tasks (3 shots x 2 seeds) with the Lightning LoRA; dry = --dry-run only
  MODE=${2:-dry}; IMGD=${3:-/content/compare/src}
  [ -d $W/ffmpeg_bins ] && export PATH=$W/ffmpeg_bins:$PATH
  export WAN_CACHE_DIR=$DATA/cache HF_HOME=$DATA/cache/huggingface TORCH_HOME=$DATA/cache/torch
  python3 "$(dirname "$0")/compare_wan.py" $OUT/tasks.json $IMGD --lora || fail "tasks"
  cd $W
  t=$(date +%s)
  python3 -u wgp.py --process $OUT/tasks.json --dry-run > $OUT/dry_run_compare.txt 2>&1; rc=$?
  tail -25 $OUT/dry_run_compare.txt; rep dry_run_rc $rc; rep dry_run_sec "$(since $t)"
  [ $rc -eq 0 ] || fail "dry-run"
  python3 - <<'EOF' || fail "wgp_config int8"
import json, pathlib
p = pathlib.Path("wgp_config.json"); c = json.loads(p.read_text()) if p.exists() else {}
c["transformer_quantization"] = "int8"; c["text_encoder_quantization"] = "int8"
p.write_text(json.dumps(c, indent=4)); print("wgp_config int8 set")
EOF
  [ "$MODE" = run ] || { done_ok; exit 0; }
  t=$(date +%s)
  python3 -u wgp.py --process $OUT/tasks.json --output-dir $OUT/video 2>&1 | while IFS= read -r l; do echo "$(date +%s) $l"; done
  rep gen_total_sec "$(since $t)"
  ls -la --time-style=+%s $OUT/video
  [ "$(ls $OUT/video/*.mp4 2>/dev/null | wc -l)" -ge 6 ] || fail "expected 6 mp4"
  done_ok ;;
esac
