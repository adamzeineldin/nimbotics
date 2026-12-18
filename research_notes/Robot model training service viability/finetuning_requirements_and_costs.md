# Technical requirements and real GPU costs of fine-tuning open robot policy models (state as of 2026-11-25)

All web pages below were read on 2026-11-25 unless a different date is given. Prices are list prices seen that day. "Official" = repo README, vendor docs, model card or paper. "Community" = third-party blog, course, or unrelated paper.

## 1. Data format, observations and action representation per model

### Takeaway
The LeRobot dataset format is the de facto input for almost everything (openpi, GR00T, SmolVLA, ACT, Diffusion Policy, LingBot-VLA), but versions differ: GR00T wants LeRobot v2 plus an extra `modality.json`, LeRobot itself and LingBot want v3.0; OpenVLA/OFT (and Octo) are the outliers on RLDS. Every VLA expects multi-view RGB + proprioceptive state + a language instruction and outputs continuous action chunks, except vanilla OpenVLA (single image, discretised 7-DoF, no chunking).

### Cited Findings
**LeRobot dataset format**
- LeRobotDataset v3.0 is included in `lerobot >= 0.4.0`; it stores many episodes per Parquet/MP4 file (v2 used one file per episode), with `meta/info.json`, `meta/stats.json`, `meta/tasks.parquet`, `meta/episodes/`, `data/`, `videos/`. A converter exists: `python -m lerobot.scripts.convert_dataset_v21_to_v30`. Datasets can also be stored as LanceDB tables. — [LeRobot docs: LeRobotDataset v3.0](https://huggingface.co/docs/lerobot/lerobot-dataset-v3)

**pi0 / pi0-FAST / pi0.5 (openpi)**
- Base checkpoints offered for fine-tuning: `pi0_base`, `pi0_fast_base`, `pi05_base`. No model newer than pi0.5 is listed in the repo. Fine-tuning data is a LeRobot dataset (version not stated in the README). — [openpi README](https://github.com/Physical-Intelligence/openpi)
- PyTorch support exists for pi0 and pi0.5 (validated on LIBERO); NOT supported in PyTorch: pi0-FAST, mixed precision, FSDP, LoRA training, EMA weights. LoRA is therefore JAX-only in openpi. — [openpi README](https://github.com/Physical-Intelligence/openpi)
- LeRobot ships its own pi0 port: `--policy.type=pi0`, `--policy.pretrained_path=lerobot/pi0_base`, default chunk size 50, absolute actions by default with optional relative actions; flags `train_expert_only` (freeze VLM, train only action expert) and `freeze_vision_encoder`. — [LeRobot docs: pi0](https://huggingface.co/docs/lerobot/pi0)
- `lerobot/pi05_base` model card: "4B params", inputs "images (multi-view), proprio/state, optional language instruction", outputs continuous actions, base model `google/paligemma-3b-pt-224`. — [HF model card lerobot/pi05_base](https://huggingface.co/lerobot/pi05_base)
- pi0 uses flow matching for continuous actions, inherits a 3B-parameter VLM, outputs at up to 50 Hz. — [LeRobot docs: pi0](https://huggingface.co/docs/lerobot/pi0)

**NVIDIA GR00T (N1 → N1.7)**
- Current release is GR00T N1.7 ("General Availability"), `nvidia/GR00T-N1.7-3B`, 3B params. N1.5 and N1.6 remain on `n1d5`/`n1d6` branches. N1 paper is March 2025 (arXiv 2503.14734). No N2 is mentioned. — [Isaac-GR00T README](https://github.com/NVIDIA/Isaac-GR00T)
- Data format: "a flavor of the LeRobot v2 dataset format with an additional `meta/modality.json` file" (`info.json`, `episodes.jsonl`, `tasks.jsonl`, `modality.json`, parquet + mp4). LeRobot v3 data must be converted back with `convert_v3_to_v2.py`. — [Isaac-GR00T README](https://github.com/NVIDIA/Isaac-GR00T)
- N1.7 action space: relative end-effector actions (deltas from current pose); action horizon 40 (up from 16); state/action dimension 132 (up from 29). — [Isaac-GR00T README](https://github.com/NVIDIA/Isaac-GR00T)
- N1.7 inputs: variable number of uint8 RGB camera frames, floating-point proprioception vector, text instruction, integer embodiment ID; outputs continuous action vectors. Architecture: SigLip2 vision, Cosmos-Reason2-2B VLM backbone, DiT flow-matching action head with per-embodiment MLPs. — [HF model card nvidia/GR00T-N1.7-3B](https://huggingface.co/nvidia/GR00T-N1.7-3B)

**OpenVLA / OpenVLA-OFT**
- OpenVLA: 7B parameters, pretrained on 970k real robot demonstrations. — [OpenVLA paper abstract](https://arxiv.org/abs/2406.09246)
- Data: "We natively support arbitrary datasets in RLDS format"; a custom PyTorch Dataset wrapper is the alternative. Single image input in the example, 7-DoF action, "256-bin action discretization", "OpenVLA is not trained with action chunking". Model names reference 224px (`prism-dinosiglip-224px`). — [openvla README](https://github.com/openvla/openvla)
- OpenVLA-OFT: 2 input images (third-person + wrist) plus proprioceptive state, continuous actions via L1 regression with action chunking; claims 25–50x faster inference than vanilla OpenVLA fine-tuning. — [openvla-oft README](https://github.com/moojink/openvla-oft)

**SmolVLA**
- 450M-parameter model (`lerobot/smolvla_base`); inputs: multiple camera views, sensorimotor state, natural-language instruction; outputs an action chunk. The base expects camera keys `camera1`, `camera2`, `camera3` — a `--rename_map` is required or training stops with a feature mismatch. LeRobot dataset format. — [LeRobot docs: SmolVLA](https://huggingface.co/docs/lerobot/smolvla)

**ACT, Diffusion Policy (LeRobot implementations)**
- Both are first-class LeRobot policies (`act`, `diffusion`) trained from scratch on LeRobot datasets; no language input is needed for single-task use. — [LeRobot hardware guide](https://huggingface.co/docs/lerobot/main/hardware_guide.md)

**Octo**
- Octo-Base 93M params, Octo-Small 27M; multiple RGB cameras plus language or goal image; history window 2; predicts next 4 actions. Pretraining took 8 h (Small) / 14 h (Base) on a TPUv4-128 pod. — [octo README](https://github.com/octo-models/octo)

**Newer open models (2026)**
- LeRobot now also lists `xvla`, `wall_x`, `eo1`, `multi_task_dit`, `groot`, `pi0_fast`, `pi05` as trainable policies. — [LeRobot hardware guide](https://huggingface.co/docs/lerobot/main/hardware_guide.md)
- LingBot-VLA (Robbyant / Ant Group): weights and code first released 2026-01-27, codebase update 2026-04-30; "LingBot-VLA-4B" built on Qwen2.5-VL-3B-Instruct; post-training data must be LeRobot v3.0 (v2.1 converter provided); claims 1.5–2.8x training speed-up vs other VLA codebases; a depth-input variant exists. — [lingbot-vla README](https://github.com/Robbyant/lingbot-vla)
- LingBot-VLA 2.0 reported July 2026 as fully open-sourced, with company-reported latency below 130 ms on an RTX 4090 (trade press, company-reported). — [Robotics & Automation News](https://roboticsandautomationnews.com/2026/03/13/robbyant-open-sources-lingbot-vla-model-as-a-universal-brain-for-robots/99640); [IT Brief](https://itbrief.news/story/robbyant-open-sources-robot-model-for-multiple-types)
- Xiaomi-Robotics-0: 4.7B params, multi-view images + language + proprio state, action chunks; post-training code and sample data in `xr0/`; described as "optimized for consumer GPUs". Full post-training pipeline available as of 2026-04-27. — [Xiaomi-Robotics-0 README](https://github.com/XiaomiRobotics/Xiaomi-Robotics-0); [project page](https://robotics.xiaomi.com/xiaomi-robotics-0.html)
- VLA Foundry (TRI, April 2026): open framework for LLM/VLM/VLA training with models released "under a permissive license". — [arXiv 2604.19728](https://arxiv.org/pdf/2604.19728)

### Inferences
- A service that emits LeRobot v3.0 natively and can down-convert to v2.1 (+ GR00T `modality.json`) and export RLDS covers every model in this list. Three exporters, not ten.
- Because each model has its own camera-key names, state/action dimensionality and action convention (absolute joints for pi0 default, relative EEF for GR00T N1.7, 7-DoF delta EEF for OpenVLA), the per-customer mapping work (which camera is `camera1`, what the 132-dim padded state means) is the real integration cost, not the file format.
- Sim-generated data must reproduce the customer's exact camera placement, resolution and control frequency; these are implicit parts of the "format".

### Gaps
- Exact image resolutions and camera counts per model were not confirmed from primary sources this session (commonly cited: 224x224 for pi0/OpenVLA/PaliGemma-based models; up to 3 cameras for pi0). Treat as unverified.
- The LeRobot dataset version pinned by openpi's own training code was not confirmed (README does not state it).
- Octo's fine-tuning data format is not stated on its README (it is RLDS-based in practice, unverified here), and its maintenance status in 2026 could not be confirmed. It appears superseded by the VLAs above.
- No verification of whether anything newer than pi0.5 was open-sourced by Physical Intelligence; the repo lists none.

## 2. How many demonstrations are needed

### Takeaway
Official guidance clusters at ~50 episodes per task for small policies (ACT, SmolVLA), ~100 for OpenVLA, and "at least 200" for a GR00T N1.7 real-robot task; 25 episodes is documented as too few for SmolVLA. An October 2026 scaling study shows the fine-tuning recipe can matter more than the demo count.

### Cited Findings
- SmolVLA (official): "We recommend recording ~50 episodes of your task as a starting point"; reference dataset is 50 episodes over 5 cube positions (10 each); "We tried similar dataset with 25 episodes, and it was not enough leading to a bad performance." — [LeRobot docs: SmolVLA](https://huggingface.co/docs/lerobot/smolvla)
- ACT (official LeRobot docs): "often achieves high success rates with just 50 demonstrations". — [LeRobot docs: ACT](https://huggingface.co/docs/lerobot/act)
- OpenVLA (official README): "OpenVLA typically requires fine-tuning on a small demonstration dataset (~100 demos)". — [openvla README](https://github.com/openvla/openvla)
- OpenVLA paper fine-tuning experiments reportedly used 10–150 demos per task (secondary summary; not confirmed against the paper text). — [visual-slam-roadmap summary](https://raw.githubusercontent.com/changh95/visual-slam-roadmap/main/level-11-world-models-spatial-ai/openvla.md)
- GR00T N1.7 (official NVIDIA workflow): "collect at least 200 episodes before fine-tuning" for an apple-to-plate task; fine-tune uses real-world LeRobot data only in that guide. — [NVIDIA GR00T e2e workflow docs](https://docs.nvidia.com/learning/physical-ai/gr00t-e2e-workflow/latest/real-robot-workflow/real-fine-tuning-and-leapp.html)
- GR00T repo README gives no recommended count (example dataset has 5 episodes). — [Isaac-GR00T README](https://github.com/NVIDIA/Isaac-GR00T)
- Diffusion Policy original paper: one real task used 136 demonstrations (per search summary of the paper). — [Diffusion Policy paper](https://arxiv.org/pdf/2303.04137)
- Scaling study on a physical SO-101 (Oct 2026, 1,340 scored episodes): ACT from scratch went from 1/40 successes at 12 demos to 37/40 at 100 demos; pi0.5 (action-expert fine-tune) got 16/40 at 12 demos and 28/40 at 25 demos, then plateaued near 70%; SmolVLA and Diffusion Policy peaked near 50%. pi0.5 LoRA succeeded in 4 of 110 episodes versus 130 of 200 for action-expert fine-tuning. Same checkpoint tested twice differed by 2 successes in 10 on average. — [arXiv 2610.37170](https://arxiv.org/abs/2610.37170)
- openpi maintainers (DROID training README): "experimented with LoRA for cheaper finetuning, but haven't found the policies to perform well so far". — [openpi DROID README_train mirror](https://huggingface.co/Sichang0621/openpi-oft/blob/main/examples/droid/README_train.md)

### Inferences
- A sensible default job size for cost modelling is 50–200 episodes per task (roughly 45k–180k frames at 30 fps x 30 s per episode, using LeRobot's own sizing example).
- VLAs are more data-efficient at very low counts (12–25 demos), but a small from-scratch ACT can beat them at 100+ demos on a single narrow task. A service should not assume "bigger model = better result for the customer".
- Two independent sources (openpi maintainers and the Oct 2026 study) say LoRA on pi-family models underperforms. The cheap >22.5 GB LoRA path is therefore not a safe default for pi0/pi0.5; "train action expert only" or full fine-tune is.
- All these counts are for real teleoperated demos. None of the sources quantify how many simulated episodes substitute for one real one.

### Gaps
- No official pi0/pi0.5 demo-count guidance was found in the openpi README. (Unverified recollection: the pi0 paper describes fine-tuning with roughly 1–20 hours of task data.)
- No official N1.5/N1.6 episode-count guidance found.
- No source found on sim-to-real demo exchange rates for these specific models.
- Evaluation noise (2 in 10) means proving a fine-tune "worked" needs many rollouts; no source on the cost of that.

## 3. GPU / VRAM requirements and GPU-hours

### Takeaway
Small policies (ACT, Diffusion, SmolVLA) fit on a 24 GB L4/A10-class card and finish in roughly 1–6 hours; pi0/pi0.5/GR00T need 40 GB+ (or 70 GB+ for full openpi fine-tunes) and take roughly 4–15 GPU-hours for a 50-episode task; OpenVLA LoRA takes 10–15 hours on one 80 GB A100 and full fine-tuning 40–120 A100-hours.

### Cited Findings
**Official VRAM numbers**
- openpi: inference > 8 GB; LoRA fine-tuning > 22.5 GB (RTX 4090 example); full fine-tuning > 70 GB (A100 80GB / H100). Multi-GPU via `fsdp_devices` (JAX) or `torchrun` (PyTorch). — [openpi README](https://github.com/Physical-Intelligence/openpi)
- LeRobot VRAM envelopes at batch size 8 with AdamW: Light BC (`act`, `vqbet`, `tdmpc`) ~2–6 GB; `diffusion`, `multi_task_dit` ~8–14 GB; `smolvla` ~10–16 GB; Large VLA (`pi0`, `pi0_fast`, `pi05`, `xvla`, `wall_x`) ~24–40 GB ("24 GB tight at BS 1"); `groot`, `eo1` ~24–40 GB. Memory scales about linearly with batch size. — [LeRobot hardware guide](https://huggingface.co/docs/lerobot/main/hardware_guide.md)
- GR00T N1.7: "1 or more GPUs with 40 GB+ VRAM recommended", "We recommend H100 or L40 nodes". Single-GPU batch-1 step time: H100 115.5 ms, L40 190.5 ms, RTX Pro 6000 119.3 ms; max batch: H100 409, L40 213, RTX Pro 6000 502. — [Isaac-GR00T README](https://github.com/NVIDIA/Isaac-GR00T)
- GR00T N1.5 README (2025): tested for fine-tuning on H100, L40, RTX 4090 and A6000. — [Isaac-GR00T n1d5 README](https://raw.githubusercontent.com/NVIDIA/Isaac-GR00T/n1d5/README.md)
- OpenVLA LoRA: `--batch_size 16` "requires ~72 GB GPU memory"; works on a smaller GPU "as long as it has at least ~27 GB of memory"; reference is "a single A100 GPU with 80 GB VRAM", LoRA rank 32. Full fine-tuning: "a full node of 8 A100 GPUs". — [openvla README](https://github.com/openvla/openvla)
- OpenVLA-OFT: "Between 1-8 GPUs with 27-80 GB" (bfloat16); inference ~16 GB (LIBERO) / ~18 GB (ALOHA). — [openvla-oft README](https://github.com/moojink/openvla-oft)

**Official time numbers**
- SmolVLA: "Training the model for 20k steps will roughly take ~4 hrs on a single A100 GPU" (batch 64). — [LeRobot docs: SmolVLA](https://huggingface.co/docs/lerobot/smolvla)
- LeRobot indicative wall-clock for 5 epochs on ~50 episodes (~45k frames, 640x480), stated as ±50%:
  - `act`, batch 8: ~30–60 min on RTX 4090/3090; ~1–2 h on L4/A10G
  - `diffusion`, batch 8: ~2–4 h on RTX 4090/3090
  - `smolvla`: ~3–6 h on L4/A10G (batch 4); ~1–2 h on A100 40GB (batch 16)
  - `pi0` / `pi05`, batch 4: ~4–8 h on a single A100 40GB
  — [LeRobot hardware guide](https://huggingface.co/docs/lerobot/main/hardware_guide.md)
- LeRobot measured reference on 4x H100 80GB, 5000 steps, batch 32 per GPU, ~50-episode dataset: `diffusion` 16m17s; `smolvla` 27m49s (full model trained); `pi05` 3h41m (2.548 s/update, gradient checkpointing, bfloat16, vision encoder + expert trained). — [LeRobot hardware guide](https://huggingface.co/docs/lerobot/main/hardware_guide.md)
- LeRobot: "Robotics imitation learning typically converges in 5–10 epochs over the dataset"; 4 GPUs ≈ 4x speed-up for compute-bound runs. — [LeRobot hardware guide](https://huggingface.co/docs/lerobot/main/hardware_guide.md)
- LeRobot pi0 example command: `--steps=3000 --batch_size=32` with gradient checkpointing and bfloat16. — [LeRobot docs: pi0](https://huggingface.co/docs/lerobot/pi0)
- GR00T N1.7 official real-robot recipe: 10,000 steps, global batch size 32, 1 GPU, "L40-class GPU or better", at least 40 GB VRAM; wall-clock not stated. Repo README example: 2,000 steps, batch 32, "train for a few thousand steps". — [NVIDIA GR00T e2e workflow docs](https://docs.nvidia.com/learning/physical-ai/gr00t-e2e-workflow/latest/real-robot-workflow/real-fine-tuning-and-leapp.html); [Isaac-GR00T README](https://github.com/NVIDIA/Isaac-GR00T)
- GR00T N1.5 via Isaac Lab Arena example: 20,000 steps on 8 GPUs with batch size 24, LLM frozen, visual backbone + projector + diffusion head tuned. — [Isaac Lab Arena policy post-training](https://isaac-sim.github.io/IsaacLab-Arena/html/pages/example_workflows/static_manipulation/step_4_policy_training.html)
- OpenVLA paper: full fine-tuning used 8 A100s for 5–15 hours per task; LoRA fine-tunes a new task "within 10-15 hours on a single A100 GPU" (8x compute reduction), training 1.4% of parameters. — [OpenVLA paper](https://arxiv.org/pdf/2406.09246)
- openpi full pi0-FAST training on DROID (not a customer-sized job): ~2 days on 8x H100 (100k iterations, batch 256). — [openpi DROID README_train mirror](https://huggingface.co/Sichang0621/openpi-oft/blob/main/examples/droid/README_train.md)
- GR00T N1.7 pretraining (for scale only): model card energy estimate implies 64 nodes x 4 GB200 GPUs for 120 hours. — [HF model card nvidia/GR00T-N1.7-3B](https://huggingface.co/nvidia/GR00T-N1.7-3B)

**Community anecdotes**
- ACT, 50 episodes: about 6 h on a laptop RTX 3060 8GB, about 2–3 h on RTX 4090 or A100. — [Seeed Studio SO-ARM course ch. 15](https://wiki.seeedstudio.com/robotics/soarm_physical_ai_course_chapter_15/)
- ACT, 50 episodes / ~40,000 frames on DGX Spark: ~3.9 steps/s, roughly 7 h. — [DevelopersIO blog](https://dev.classmethod.jp/en/articles/lerobot-so-arm101-act-training-eval/)
- OpenVLA fine-tune, 150k steps on a single A100: around 56 hours (unrelated soft-robot paper). — [arXiv 2510.17369](https://arxiv.org/pdf/2510.17369)
- RoboTwin pi0 guide: LoRA on 24 GB 4090s using 2 GPUs with `fsdp_devices=2`; full fine-tune needs 4x A100 40GB or 2x A100 80GB. — [RoboTwin pi0 docs](https://robotwin-platform.github.io/doc/usage/Pi0.html)
- OpenVLA-OFT LIBERO default reported as 8x A100 at ~27 GB/GPU (third-party skills page, low reliability). — [skills.sh page](https://skills.sh/orchestra-research/ai-research-skills/fine-tuning-openvla-oft)

### Inferences
- Official LeRobot ACT timings (0.5–2 h for 5 epochs) and community ACT timings (2–7 h) differ by about 3–5x because community recipes run the default ~100k steps rather than 5 epochs. Cost models should carry both a "short" and a "default-recipe" figure.
- The 4x H100 pi05 reference (3h41m x 4 = 14.7 GPU-hours for 5000 steps at effective batch 128 = 640k samples) is roughly 14 passes over a 45k-frame dataset; the single-A100 "4–8 h" figure is 5 passes at batch 4. Realistic pi0.5 jobs therefore span roughly 4–15 GPU-hours.
- GR00T N1.7 wall-clock for the official 10k-step recipe is not published. Batch-1 step time (115–190 ms) is a lower bound per step; at batch 32 a plausible assumption of 0.5–1.5 s/step gives about 1.4–4.2 hours on one H100/L40-class GPU. This is an assumption, not a measurement.
- 24 GB cards (L4, A10, 4090) are enough for the small tier only. The mid tier needs L40S 48GB / A100 40GB at minimum, and full openpi fine-tunes need an 80 GB card.

### Gaps
- No official or community wall-clock for a customer-sized pi0/pi0.5 fine-tune in openpi itself (JAX) was found; only the LeRobot port has published timings.
- No published wall-clock for GR00T N1.5/N1.6/N1.7 fine-tunes found.
- No OpenVLA-OFT step counts or hours found in the README (the paper was not read this session).
- No VRAM/time figures found for Xiaomi-Robotics-0 or LingBot-VLA post-training on a single GPU.
- Octo fine-tuning compute: the README gives none. (Unverified recollection: the Octo paper cites a few hours on a single 24 GB GPU.)

## 4. Licences: can a third party fine-tune commercially for a customer?

### Takeaway
Code is permissive almost everywhere (Apache-2.0 or MIT). The constraints sit in the weights: pi-family weights carry the Gemma terms, OpenVLA weights carry the Llama 2 Community License, GR00T uses NVIDIA's own Open Model License (stated as commercially usable). None of the sources read flags a non-commercial-only licence, but two impose pass-through obligations.

### Cited Findings
- openpi code: Apache-2.0; the repo ships a `LICENSE_GEMMA.txt`; the README does not state a weights licence. — [openpi README](https://github.com/Physical-Intelligence/openpi)
- `lerobot/pi05_base` weights are tagged "License: gemma", base model `google/paligemma-3b-pt-224`. — [HF model card lerobot/pi05_base](https://huggingface.co/lerobot/pi05_base)
- LeRobot's pi0 doc says the model "follows the Apache 2.0 License, consistent with the original OpenPI repository" — this conflicts with the `gemma` tag on the pi05 weights card. — [LeRobot docs: pi0](https://huggingface.co/docs/lerobot/pi0); contradicted by [HF model card lerobot/pi05_base](https://huggingface.co/lerobot/pi05_base)
- Gemma Terms of Use (last modified 2026-04-01): Google may restrict usage it reasonably believes violates the agreement; distributors of Gemma or "Model Derivatives" must include the Section 3.2 use restrictions as an enforceable provision in downstream agreements. — [Gemma Terms of Use](https://ai.google.dev/gemma/terms)
- GR00T: code Apache 2.0, weights under the NVIDIA Open Model License; README says "GR00T N1.7 is fully commercially usable"; model card says "This model is ready for commercial/non-commercial use." — [Isaac-GR00T README](https://github.com/NVIDIA/Isaac-GR00T); [HF model card nvidia/GR00T-N1.7-3B](https://huggingface.co/nvidia/GR00T-N1.7-3B)
- OpenVLA: code MIT; "our pretrained models may inherit restrictions from the underlying base models"; both released models "are derived from Llama-2, and as such are subject to the Llama Community License." — [openvla README](https://github.com/openvla/openvla)
- OpenVLA-OFT code: MIT. — [openvla-oft README](https://github.com/moojink/openvla-oft)
- Octo: MIT. — [octo README](https://github.com/octo-models/octo)
- LingBot-VLA: Apache-2.0 (no separate weights licence stated); depends on Qwen2.5-VL-3B-Instruct base weights. — [lingbot-vla README](https://github.com/Robbyant/lingbot-vla)
- Xiaomi-Robotics-0: Apache 2.0 (no separate weights licence stated). — [Xiaomi-Robotics-0 README](https://github.com/XiaomiRobotics/Xiaomi-Robotics-0)
- MuJoCo Warp: Apache 2.0. — [mujoco_warp README](https://raw.githubusercontent.com/google-deepmind/mujoco_warp/main/README.md)

### Inferences
- Fine-tuning any of these for a paying customer looks permitted on the face of the licences read, but a pi0/pi0.5 or OpenVLA fine-tune handed to a customer is a derivative that carries the Gemma or Llama 2 use restrictions with it; the service contract would need to pass those through.
- The licence status of pi0-family weights is ambiguous (Apache per LeRobot docs, Gemma per weight tag). Treat it as Gemma-terms until confirmed.
- GR00T N1.7 and the Apache-licensed Chinese models (LingBot, Xiaomi) look cleanest for commercial work, pending a read of the actual NVIDIA Open Model License text.

### Gaps
- The full text of the NVIDIA Open Model License and the Llama 2 Community License was not read; the licences of earlier GR00T versions (N1, N1.5, N1.6) were not checked — older GR00T weights may have had different terms.
- SmolVLA, ACT and Diffusion Policy licences were not confirmed from a primary source this session (believed Apache-2.0 via LeRobot / MIT for original repos; unverified).
- Qwen2.5-VL-3B-Instruct's licence (LingBot's base) was not checked; some Qwen sizes have had non-commercial research licences historically.
- Not legal advice; no source found that addresses "fine-tuning as a service" specifically.

## 5. Cloud GPU pricing (seen 2026-11-25) and Modal specifics

### Takeaway
Modal's serverless list prices run from $0.80/h (L4) to $3.95/h (H100), about 1.2–2x RunPod for the same card; Modal gives $30/month free on the Starter plan and an unspecified "thousands" in startup credits. Modal documents robot-policy training examples (Isaac Lab, mjlab) but nothing for LeRobot or VLAs.

### Cited Findings
**Modal (per-second billing; hourly = per-second x 3600, calculated)**

| GPU | $/s | $/h |
|---|---|---|
| B300 | 0.001972 | 7.10 |
| B200 | 0.001736 | 6.25 |
| H200 | 0.001261 | 4.54 |
| H100 | 0.001097 | 3.95 |
| RTX PRO 6000 | 0.000842 | 3.03 |
| A100 80GB | 0.000694 | 2.50 |
| A100 40GB | 0.000583 | 2.10 |
| L40S | 0.000542 | 1.95 |
| A10 | 0.000306 | 1.10 |
| L4 | 0.000222 | 0.80 |
| T4 | 0.000164 | 0.59 |

— [Modal pricing](https://modal.com/pricing)
- Modal CPU: $0.0000131 per physical core per second (≈ $0.047/core-hour; 1 core = 2 vCPU). Memory: $0.00000222 per GiB-second (≈ $0.008/GiB-hour). Volumes $0.09/GiB-month with 1 TiB free. Egress $0.04/GiB. — [Modal pricing](https://modal.com/pricing)
- Modal multipliers: region selection "1.15 - 1.75x base prices"; non-preemptible execution "3x base prices". — [Modal pricing](https://modal.com/pricing)
- Modal plans: Starter $0 base with "$30 / month free credits"; Team $250 base with "$100 / month free credits"; academics up to $10k. — [Modal pricing](https://modal.com/pricing)
- Modal startup programme: "Unlock thousands of free GPU credits"; no fixed amount published; eligibility is VC funding from Modal's partner network or over $1M raised from any fund (Seed–Series A tier); "Credits last 1 year and cannot be reinstated"; one-time. — [Modal for Startups](https://modal.com/startups)
- Modal has official robotics training examples: an Isaac Lab example training a quadruped policy on a multi-GPU Function, and an mjlab (MuJoCo-based) motion-imitation example that trains and records a policy with checkpoints in a Volume. No LeRobot / VLA example surfaced. — [Modal Isaac Lab example](https://modal.com/docs/examples/isaac_lab); [Modal mjlab example](https://modal.com/docs/examples/mjlab_motion_imitation)

**RunPod (on-demand $/h, Secure / Community)**
- RTX 4090 0.89 / 0.34; RTX 5090 1.39 / 0.69; L4 0.69 / 0.44; A40 0.59 / 0.35; RTX A6000 0.69 / 0.33; L40S 1.09 / 0.79; A100 80GB PCIe 2.09 / 1.19; A100 80GB SXM 2.19 / 1.39; H100 PCIe 2.89 / 1.99; H100 SXM 4.39 / 2.69; H200 5.29 / 3.59; B200 7.99 / 5.98. (Community column was read from page structured data, not the visible table.) — [RunPod pricing](https://www.runpod.io/pricing)

**Lambda (on-demand $/GPU-h)**
- A10 24GB 1.29; A6000 48GB 1.09; A100 40GB 1.99; A100 80GB (8x only) 3.19; H100 PCIe 1x 3.79; H100 SXM 1x 4.89; H100 8x 4.59; B200 1x 7.99; GH200 96GB 2.59. No H200 listed. — [Lambda pricing](https://lambda.com/pricing)

**Hugging Face Jobs**
- `lerobot-train --job.target=<flavor>` submits training directly to HF Jobs (per-second billing; flavours `t4-small`, `l4x1`, `l4x4`, `a10g-small/large/largex2/largex4`, `a100-large`; default 48 h timeout). — [LeRobot hardware guide](https://huggingface.co/docs/lerobot/main/hardware_guide.md)

### Inferences
- Modal's "3x for non-preemptible" matters: a 10-hour OpenVLA job on preemptible capacity must checkpoint and resume, or pay 3x. All arithmetic in section 6 uses preemptible base prices.
- HF Jobs being wired into `lerobot-train` with one flag is direct competition for the "we run the GPU for you" half of the service for any customer using LeRobot-supported policies.
- $30/month of Modal Starter credit covers roughly 3–25 small-tier jobs or 1–3 mid-tier jobs (from section 6 figures).

### Gaps
- The Modal multiplier wording ("non-preemptible 3x") was extracted by an automated summary of the pricing page; verify on the page before relying on it.
- Together and Replicate GPU pricing was not checked (neither is a natural fit for custom multi-hour training containers).
- HF Jobs per-flavour prices were not fetched.
- Spot/reserved discounts and Modal's maximum GPUs per container were not checked.

## 6. Estimated GPU cost per fine-tuning job (arithmetic shown)

### Takeaway
At Modal list prices one successful run costs about $1–10 for a small model, about $8–60 for pi0.5/GR00T-class, and about $25–40 (LoRA) to $100–300 (full) for OpenVLA 7B. GPU spend per job is small relative to any plausible service price; the cost drivers are reruns, evaluation and engineering time.

### Cited Findings
All hours come from section 3; all prices from section 5 ([Modal pricing](https://modal.com/pricing), [RunPod pricing](https://www.runpod.io/pricing)). Job = one task, ~50 episodes (~45k frames) unless noted.

**Small: ACT**
- Official short recipe, L4: 1–2 h x $0.80 = **$0.80–1.60**. On A10: 1–2 h x $1.10 = **$1.10–2.20**. Hours from [LeRobot hardware guide](https://huggingface.co/docs/lerobot/main/hardware_guide.md).
- Community default recipe, A100 40GB: 2–3 h x $2.10 = **$4.20–6.30**. Hours from [Seeed Studio course](https://wiki.seeedstudio.com/robotics/soarm_physical_ai_course_chapter_15/).

**Small: SmolVLA**
- Official 20k steps on A100: 4 h x $2.10 (40GB) = **$8.40**; 4 h x $2.50 (80GB) = **$10.00**. Hours from [LeRobot docs: SmolVLA](https://huggingface.co/docs/lerobot/smolvla).
- 5-epoch recipe: A100 40GB 1–2 h x $2.10 = **$2.10–4.20**; L4 3–6 h x $0.80 = **$2.40–4.80**. Hours from [LeRobot hardware guide](https://huggingface.co/docs/lerobot/main/hardware_guide.md).

**Small: Diffusion Policy**
- 2–4 h on a 24 GB card: A10 2–4 h x $1.10 = **$2.20–4.40**. Hours from [LeRobot hardware guide](https://huggingface.co/docs/lerobot/main/hardware_guide.md) (measured on RTX 4090/3090; A10 will be slower).

**Mid: pi0 / pi0.5 (LeRobot port)**
- Single A100 40GB, batch 4, 5 epochs: 4–8 h x $2.10 = **$8.40–16.80**.
- 4x H100 reference run: 3 h 41 m = 3.683 h x 4 GPUs = 14.73 GPU-h x $3.95 = **$58.20**. Same GPU-hours on RunPod H100 PCIe Secure: 14.73 x $2.89 = **$42.58**.
- Hours from [LeRobot hardware guide](https://huggingface.co/docs/lerobot/main/hardware_guide.md).

**Large: OpenVLA 7B**
- LoRA, single A100 80GB: 10–15 h x $2.50 = **$25.00–37.50** (Modal); 10–15 h x $1.19–2.19 = **$11.90–32.85** (RunPod Community–Secure). Hours from [OpenVLA paper](https://arxiv.org/pdf/2406.09246).
- Full fine-tune: 8 A100 x 5–15 h = 40–120 GPU-h x $2.50 = **$100–300** (Modal). Hours from [OpenVLA paper](https://arxiv.org/pdf/2406.09246).
- Community long run: 56 h x $2.50 = **$140** on one A100 80GB. Hours from [arXiv 2510.17369](https://arxiv.org/pdf/2510.17369).

**CPU/RAM overhead on Modal**
- A training container with 8 physical cores and 32 GiB: 8 x $0.0472 + 32 x $0.0080 = $0.377 + $0.256 = **$0.63/h**, i.e. +16% on an H100 hour, +57% on an A10 hour, +79% on an L4 hour. Rates from [Modal pricing](https://modal.com/pricing).

### Inferences
- GR00T N1.7 official recipe (10k steps, batch 32, one 40 GB+ GPU), with the assumed 0.5–1.5 s/step from section 3: 1.4–4.2 h. On L40S: x $1.95 = **about $2.70–8.20**; on H100: x $3.95 = **about $5.50–16.50**. Assumption-based; no published wall-clock.
- Summary bands for a unit-economics model (Modal preemptible, one successful run, GPU only): small **$1–10**; mid **$8–60**; large LoRA **$25–40**; large full **$100–300**.
- Realistic all-in multiplier: a delivered model usually needs several runs (hyperparameter/recipe retries, checkpoint selection) plus CPU/RAM overhead and sim-based evaluation rollouts. A 3–5x multiplier on the single-run figure is a reasonable planning assumption (assumption, not sourced), giving roughly $5–50 small, $25–300 mid, $75–1,500 large.
- Using non-preemptible Modal capacity triples every figure; scaling the dataset from 50 to 200+ episodes or several tasks scales GPU-hours roughly linearly at fixed epochs.
- Even at the top of these ranges, compute is tens to low hundreds of dollars per job. The margin question is engineering hours per customer integration, not GPU bills.

### Gaps
- No measured numbers for full-fine-tune openpi (JAX, >70 GB) on customer-sized data; the pi0 figures are for the LeRobot port only.
- No sourced data on how many reruns a production fine-tune typically needs.
- Storage and egress for datasets/checkpoints not modelled (Modal: 1 TiB volume free, $0.04/GiB egress; a 7B checkpoint is on the order of 15 GB, so cents to about a dollar per download).

## 7. Proprietary / custom customer models

### Takeaway
No source read addresses bring-your-own-policy fine-tuning as a service directly; the complications below are mostly reasoned from the facts gathered, and this question is largely a gap.

### Cited Findings
- Even among open models there is no common training interface: openpi has separate JAX and PyTorch paths with different feature support (no LoRA, no mixed precision, no pi0-FAST in PyTorch). — [openpi README](https://github.com/Physical-Intelligence/openpi)
- Dataset expectations are model-specific even within "LeRobot format": GR00T requires v2 plus `modality.json` and a v3-to-v2 down-conversion; SmolVLA requires a camera rename map; LingBot requires v3.0 plus a robot config YAML mapping raw states/actions/images into a unified feature space. — [Isaac-GR00T README](https://github.com/NVIDIA/Isaac-GR00T); [LeRobot docs: SmolVLA](https://huggingface.co/docs/lerobot/smolvla); [lingbot-vla README](https://github.com/Robbyant/lingbot-vla)
- The fine-tuning recipe can dominate outcomes: on pi0.5, LoRA gave 4/110 successes versus 130/200 for action-expert fine-tuning. — [arXiv 2610.37170](https://arxiv.org/abs/2610.37170)
- Modal Sandboxes (the product intended for running untrusted code) are billed at non-preemptible rates: CPU $0.00003942/core-s and memory $0.00000667/GiB-s, with GPUs at standard rates. — [Modal pricing](https://modal.com/pricing)
- Derivatives of Gemma-based weights must carry Gemma use restrictions in downstream agreements; OpenVLA weights carry the Llama Community License. — [Gemma Terms of Use](https://ai.google.dev/gemma/terms); [openvla README](https://github.com/openvla/openvla)

### Inferences
- Custom code: a proprietary policy means running the customer's own training loop, dependencies and data loader. Each customer becomes a bespoke containerisation and debugging project; the "one pipeline, many models" economics only hold for the open models above.
- Recipe risk: if recipe choice swings success from ~4% to 65% on a well-known open model, the service cannot guarantee outcomes on an unknown architecture without per-customer experimentation, which is where the GPU multiplier and engineering hours go.
- IP / confidentiality: the customer's weights and training code would sit on third-party serverless GPUs (Modal or similar) under the service's account. Customers with valuable models will ask for contractual terms (NDA, no-retention, deletion attestations, possibly their own cloud account or VPC), which pushes toward "run in the customer's cloud" rather than a shared Modal workspace.
- Weights custody: the service would hold base weights in, fine-tuned weights out, plus checkpoints in volumes. This needs per-customer isolation, encryption at rest, a retention/deletion policy, and clarity on who owns the fine-tuned derivative and the generated sim data.
- Executing customer-supplied training code is arbitrary code execution; it must be sandboxed away from other customers' data and the service's credentials.
- Likely natural split: customers with proprietary models have ML teams and GPUs already and mainly lack data; customers without ML teams use open models. That suggests sim-data generation (delivered in LeRobot/RLDS form) is the more separable product, with fine-tuning as an optional add-on for open models.

### Gaps
- No sources were found or searched on: existing fine-tuning-as-a-service contracts for robot models, customer willingness to hand over weights, or Modal's compliance posture (SOC 2, HIPAA, data-processing terms, VPC options).
- No evidence gathered on how many robotics companies actually have proprietary policies versus fine-tuning open ones.

## 8. Cost of generating simulation data (MuJoCo, MJX, MuJoCo Warp, Madrona)

### Takeaway
For job-sized datasets (tens of thousands of frames) simulation and rendering compute is negligible next to training cost. GPU batch simulators report millions of physics steps per second and MuJoCo Warp advertises ray-traced rendering at "millions of frames per second", but with lower visual fidelity and no published benchmark configuration in the sources read.

### Cited Findings
- MuJoCo Warp (maintained by Google DeepMind and NVIDIA as part of the Newton project): renderer "uses ray-tracing to render MuJoCo scenes at millions of frames per second on NVIDIA GPUs"; supports meshes, textures, heightfields, flex, Gaussian splats, lighting and shadows, heterogeneous multi-camera; optional OptiX hardware ray tracing; requires an NVIDIA GPU for fast simulation (CPU for development only); Apache 2.0. — [mujoco_warp README](https://raw.githubusercontent.com/google-deepmind/mujoco_warp/main/README.md)
- MJX-Warp simulation throughput in MuJoCo docs: about 2.67M steps/s (Humanoid) and 1.96M steps/s (Aloha Pot) in JAX-FFI staged graph mode; 0.80M and 0.65M when forcing recapture each step. GPU model not given in the excerpt. — [MuJoCo docs: MJX](https://mujoco.readthedocs.io/en/stable/mjx.html)
- A MuJoCo Warp maintainer described the renderer as built to be high-throughput but lower-fidelity. — [mujoco_warp discussion #1337](https://github.com/google-deepmind/mujoco_warp/discussions/1337)
- MuJoCo Playground enables vision-based environments by integrating MJX with the Madrona batch renderer; Madrona offers a CUDA software batch ray tracer and a Vulkan rasteriser. — [MuJoCo Playground paper](https://arxiv.org/html/2502.08844v1)
- Dataset size anchor: 50 episodes x 30 fps x 30 s ≈ 45,000 frames. — [LeRobot hardware guide](https://huggingface.co/docs/lerobot/main/hardware_guide.md)
- Modal CPU price ≈ $0.047 per physical core-hour; L4 $0.80/h. — [Modal pricing](https://modal.com/pricing)

### Inferences
- Worked example under a deliberately pessimistic assumption of 30 rendered frames per second per core with classic MuJoCo offscreen rendering (assumption, not sourced): 45,000 frames x 2 cameras = 90,000 frames / 30 fps = 3,000 s = 0.83 core-hours x $0.047 = **about $0.04** on CPU. Even 100x that (4.5M frames) is about $4. If rendering needs a GPU for EGL, a whole hour of L4 is $0.80.
- So compute for sim data is small enough to ignore in unit economics for job-sized datasets; it only becomes visible at millions of episodes or with photorealistic path-traced rendering.
- The real cost of sim data is not compute: it is building the customer's scene/robot/camera model, scripting or solving successful demonstrations, video encoding into LeRobot format, and closing the visual sim-to-real gap. The "lower fidelity" remark about the Warp renderer suggests batch renderers trade away exactly the realism VLAs (pretrained on real images) may need.
- Batch renderers (Warp, Madrona) matter for RL-scale throughput, not for producing a few hundred imitation-learning episodes.

### Gaps
- No sourced frames-per-second benchmark (with GPU, resolution, camera count) was found for MuJoCo Warp, Madrona-MJX, or classic MuJoCo CPU/EGL rendering; MuJoCo Warp says nightly benchmarks are published but they were not located.
- No source found quantifying how well MuJoCo-rendered data transfers to real robots when fine-tuning these specific VLAs, which is the key technical risk for the business idea and is outside compute cost.
- Whether the Warp renderer outputs depth/segmentation alongside RGB was not confirmed.
