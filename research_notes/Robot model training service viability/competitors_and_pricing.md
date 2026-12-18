# Competitive landscape: robot model training / post-training as a service (as of 25 Nov 2026)

Reading notes for the report writer:
- "Opened" = I fetched and read the page. "Search summary" = the claim comes from a search-result digest of the page and the page itself was not opened; treat as lower confidence.
- Classification tags used throughout: DIRECT (sells roughly the same job: take a customer's model and return a better one), ADJACENT (sells an input or a neighbouring step), PARTNER/CHANNEL (could supply, resell, or host the service).
- Almost nobody in this market publishes prices. Where a price appears it is stated with its source type.

## 1. Who sells robot training data, and what do they charge?

### Takeaway
Real-world data (teleoperation and egocentric video) is where most named vendors and most 2026 venture money sit; synthetic/sim data is a smaller but fast-growing group led by Lightwheel. Public price points exist only from small vendors and aggregators: roughly $7-50 per usable teleop demo, $90-150 per fully loaded US teleop hour, $25-60 per egocentric hour; large vendors (Scale, Lightwheel, XDOF) are quote-only.

### Cited Findings

Real-world data vendors (ADJACENT; some are PARTNER candidates as data suppliers)
- Scale AI (Physical AI Data Engine): says its network collects more than 1,000 hours of demonstration data per day, delivered over 150,000 hours of physical AI data in 2025, and added 10 robotics customers in 2025; named partners Generalist AI and Physical Intelligence. Its offering includes "validation through internal policy fine-tuning" (it fine-tunes policies internally to check data quality, not as a customer-facing product). Figures are company-reported. No pricing. Opened, article dated 30 Jul 2026 — [The Robot Report](https://www.therobotreport.com/5-physical-ai-infrastructure-platforms-shaping-robotics-in-2026/)
- Scale's robotics page lists Physical Intelligence, Generalist, Cobot and Dyna as customers; a March 2026 announcement covers integrating the data engine into Universal Robots arms. Search summary — [Scale robotics](https://scale.com/robotics), [Scale + Universal Robots](https://scale.com/blog/scale-ai-universal-robots-physical-ai)
- Scale stated (Sept 2025) more than 100,000 production hours completed at its San Francisco prototyping lab plus global contributors. Search summary — [Scale blog](https://scale.com/blog/physical-ai)
- XDOF: emerged from stealth with $70M (June 2026; a16z, Lux, Spark, Thrive, WndrCo), teleoperation data pipelines across three data tiers including egocentric wearables; released open dataset ABC-130K. Search summary — [SiliconANGLE](https://siliconangle.com/2026/06/17/robotic-teleoperation-data-startup-xdof-launches-70m-funding/)
- Maxinsights: $30M seed (Oct 2026, led by Peak XV); pays people to record everyday work (cooking, cleaning) as robot training data; rival Mecka AI is mentioned as doing similar. Search summary — [Robotics & Automation News](https://roboticsandautomationnews.com/2026/10/28/maxinsights-raises-30-million-to-build-training-data-platform-for-physical-ai/106432/)
- Ropedia: $22M pre-Series A (July 2026), $30M total; egocentric video, depth, motion and audio via proprietary wearables. Search summary — [The Robot Report](https://www.therobotreport.com/ropedia-raises-22m-scale-data-collection-training-robots/)
- Human Archive: $8.2M (May 2026); egocentric video and sensor data collected through Indian home-services, hotel and restaurant businesses. Search summary — [Pulse 2.0](https://pulse2.com/human-archive-8-2-million-raised-to-build-training-data-infrastructure-for-physical-ai/amp/)
- Midcentury: $15M seed for physical AI training data. Search summary — [Dealroom](https://dealroom.co/news/156725-midcentury-raises-15m-seed-for-physical-ai-training-data/)
- Embra AI: $1M pre-seed, "data layer for robotics", SF. Search summary — [Dealroom](https://dealroom.co/news/155215-embra-ai-raises-1m-to-build-the-data-layer-for-robotics/)
- Axis Robotics: $12M seed (July 2026, led by Hack VC), data engine combining simulation with real capture. Source is sponsored content. Search summary — [The Block (sponsored)](https://theblock.co/news/sponsored/2026-07-27-axis-robotics-raised-12m-funding-to-build-the-compounding-data-engine-accelerating-physical-ai-409724)
- Tau Robotics: sends teleoperated humanoids into San Francisco homes at $30/hour per robot and uses the paid cleaning work to collect training data. Search summary — [humanoid.guide](https://humanoid.guide/tau-robotics-humanoids-clean-homes-for-30-an-hour-with-help/)

Published price points for real-world data
- Robotics Center (roboticscenter.ai, SF and Allston MA; hardware store, leasing, data marketplace, managed collection) publishes its own managed teleop prices: pilot $2,500 for 50 quality-filtered demos; "campaign" $8,000; 500-episode single-task project $8,000-15,000; per-demo $50 at 50 demos, $16 at 500, $10 at 2,000, $7 at 5,000. Opened; vendor marketing page — [Robotics Center](https://roboticscenter.ai/blog/robot-data-collection-cost)
- Same page's (unattributed) market estimates: $8-15 per simple pick-and-place episode, $25-35 per contact-rich bimanual episode; trained operator $25-50/hour; 30-60 usable demos per operator hour; "production-grade dataset (500+ demos, all costs)" $50,000-200,000; re-collection typically 30-50% of original budget; language annotation $0.25-1.00 per episode human, $0.05-0.10 VLM-assisted. The page's own numbers are internally inconsistent (per-demo totals of $3.75-20 vs headline $8-35). Opened — [Robotics Center](https://roboticscenter.ai/blog/robot-data-collection-cost)
- Aggregator figures: about $72-145/hour for real-robot teleoperation in China, $90-150/hour fully loaded in the US, $25-60/hour for egocentric wearable capture, roughly $1-15 per usable simple demonstration; per-hour quotes diverge 4-10x between vendors. Search summary; aggregator, not independently verified — [liveinthefuture.org](https://liveinthefuture.org/stories/robot-data-factory-economics.html)
- Another vendor lists $5-15 per episode for humanoid/dexterous full-body tasks and $500 per task episode for customer-shipped novel embodiments. Search summary; vendor page not identified with certainty, likely the custom-collection page — [Robotics Center custom collection](https://roboticscenter.ai/datasets/custom-collection)
- Average US robot teleoperation wage about $28/hour as of June 2026. Search summary — [ZipRecruiter](https://www.ziprecruiter.com/Jobs/Robot-Teleoperation/2)
- A vendor argument worth noting for pricing design: per-hour pricing moves the cost of rejected episodes onto the buyer; acceptance rates of 70-85% on complex tasks. Search summary — [teahose.com](https://www.teahose.com/guides/robotics-training-data)

Synthetic / simulation data vendors (ADJACENT, closest to the proposed service's data step)
- Lightwheel: reported about $100M in orders in Q1 2026 (orders, not revenue). Platform has four stages: world reconstruction and simulation, behaviour and training-data generation, evaluation and validation, deployment and improvement. Named partner PeritasAI (healthcare, up to 200 humanoids 2026-27). Customers otherwise described as "frontier AI robotics developers" and "industrial companies". No pricing. Opened, dated 19 May 2026 — [Robotics & Automation News](https://roboticsandautomationnews.com/2026/05/19/lightwheel-reports-100-million-in-q1-orders-for-physical-ai-robotics-infrastructure/101698/)
- Lightwheel product names: EgoSuite (human demonstration capture), SimFoundry (simulation environments), RoboFinals (policy testing), RoboStack (deployment and feedback). Opened; note this article is "Partner Content by Lightwheel" — [The Robot Report](https://www.therobotreport.com/5-physical-ai-infrastructure-platforms-shaping-robotics-in-2026/)
- Physicl: $10M seed led by Inovia (announced 6 Nov 2026). Sells "Studio": 10,000 3D environments and 100,000 asset models for building scenes that generate synthetic training data. Early customer SpAItial (a world-model builder). Says it wants to focus on post-training models on hard edge cases, but the article does not say Physicl runs the training. TechCrunch calls the category "crowded"; founder calls it "very young and very blurry sometimes". No pricing. Opened — [TechCrunch](https://techcrunch.com/2026/11/06/physicl-raises-10m-to-make-the-digital-world-real-enough-for-robots/)
- Veeda AI: ex-NVIDIA researchers, Toronto, virtual environments for robots to learn and practise tasks; headline says $90M raised (Aug 2026). Search summary, amount from headline only — [bne IntelliNews](https://www.intellinews.com/slovenian-led-veeda-ai-raises-90mn-to-build-virtual-worlds-for-robots-463446/)
- NdotLight (Seoul): synthetic robotics training-data platform, undisclosed early round (Aug 2026). Search summary — [Dealroom](https://app.dealroom.co/news/note/ndotlight-raises-early-vc-to-scale-robotics-training-data-platform)
- Genesis AI: $105M seed (July 2025, Eclipse and Khosla); builds robot foundation models using synthetic data from its own physics engine, i.e. a model builder rather than a data vendor. Dated 1 Jul 2025 — [TechCrunch](https://techcrunch.com/2025/07/01/genesis-ai-launches-with-105m-seed-funding-from-eclipse-khosla-to-build-ai-models-for-robots)

### Inferences
- Real teleop data sets the price anchor a sim-data service will be compared against: about $7-50 per accepted demo at small scale. A sim-generated episode must be priced far below that or sold on something other than episode count (a verified model, a pass-rate improvement).
- Large buyers (foundation-model labs) already have Scale, XDOF and Lightwheel relationships. The price-transparent, small-ticket end ($2.5k-15k pilots) is served only by small shops such as Robotics Center, which suggests the under-served buyer is the small robotics team, not the lab.
- Lightwheel's roughly $100M quarterly order book shows that customers pay real money for sim data plus evaluation bundled together, but at enterprise contract sizes a solo founder cannot match on assets or headcount.

### Gaps
- No public pricing found for Scale AI, XDOF, Lightwheel, Physicl, Veeda or any egocentric vendor; all are quote-based. Contract sizes are unknown beyond Lightwheel's aggregate order figure.
- Not researched within the tool-call budget (no sourced facts collected): Sensei, Micro1, Encord, Labelbox robotics, Claru, Bifrost, Parallel Domain, SceniX, Skild. Their presence or pricing should not be assumed from these notes.
- The search digest linked a World Labs blog post (28 Jul 2026) on real-to-sim-to-real to "SceniX"; I did not open it and cannot confirm the attribution — [World Labs blog](https://www.worldlabs.ai/blog/real-to-sim-to-real)
- No practitioner discussions (Hacker News, Reddit, X) on what teams actually pay were retrieved.

## 2. Who offers fine-tuning of robot policies / VLAs as a managed service or platform?

### Takeaway
The most important new entrant is Physical Intelligence itself: its Pi API beta (13 Oct 2026) is hosted fine-tuning plus hosted inference for its own models, on the customer's teleop data, with no published price. Everything else is either open tooling plus rented GPUs (Hugging Face LeRobot + Jobs, NVIDIA GR00T tooling, AWS SageMaker recipes) or GPU clouds marketing to physical AI; none found bundles data generation with the fine-tune.

### Cited Findings

Model owners offering hosted fine-tuning (DIRECT for the "fine-tune pi0" slice; also a platform risk)
- Physical Intelligence Pi API beta, reported 13 Oct 2026: outside teams upload teleoperated demonstrations, fine-tune a Pi model on PI-managed compute, and call it through a cloud-hosted inference gateway; loop is collect demos, fine-tune, deploy, record failures, collect targeted demos, retrain. Waitlisted (pi.website/waitlist). Pricing not disclosed. Design partners: Actor, Almond, Chef Robotics, CloudChef, Omakase, AgRobotics, Formic, Foundry, Deft, Ultra, Weave, Dream Machines. Primary announcement is at pi.website/blog/api-beta (not opened by me). Opened secondary source — [AlphaSignal](https://alphasignal.ai/news/physical-intelligence-opens-its-robot-brain-api-to-outside-teams)
- Secondary coverage says charges will cover fine-tuning, storage, hosted inference and network usage, but no rates or billing units are public and pi.website/pricing returned 404 at time of writing. Search summary; low-quality aggregator — [aipricing.guru](https://www.aipricing.guru/news/physical-intelligence-api-beta-pricing-impact-october-2026/)
- Runway Robotics: product is Praxis-1, a "world action model" with open weights (Apache 2.0) on Hugging Face, fine-tuning code (full and LoRA) on GitHub, LeRobot integration, and hosted inference on Reactor. Page says "A single Praxis-1 checkpoint adapts to new embodiments with fine-tuning"; deployment enquiries go to a "Contact our robotics team" link. No pricing, no named customers. Opened — [Runway Robotics](https://runway.com/product/robotics)
- Conflict to note: a search digest described Runway as licensing a "GWM-1" backbone, working with customers to fine-tune it on their demonstrations, and offering synthetic data generation. The live product page I opened mentions none of that and describes only Praxis-1. Treat the GWM-1 / synthetic-data description as older or unverified — [Runway policy model page](https://runwayml.com/product/robotics/policy-model)

Open tooling plus pay-as-you-go compute (ADJACENT; also the "do it yourself" alternative that caps what a service can charge; PARTNER as compute supplier)
- Hugging Face Jobs: runs any training command (including LeRobot's) on HF infrastructure, billed per minute. Current GPU rates per hour: T4 small $0.40; L4 $0.80; A10G small $1.00, large $1.50; L40S $1.80 (4x $8.30, 8x $23.50); A100 80GB $2.50 (4x $10, 8x $20); RTX PRO 6000 96GB $2.75; H200 141GB $5.00 (8x $40). Default timeout 30 minutes. Opened, primary — [HF Jobs pricing](https://huggingface.co/docs/hub/jobs-pricing)
- LeRobot is positioned by The Robot Report as one of five physical-AI infrastructure platforms: open-source models, datasets and tools, LeRobotDataset v3.0, v0.6.0 with a unified evaluation command and benchmarks; integrates NVIDIA GR00T models and Isaac Lab-Arena. Opened — [The Robot Report](https://www.therobotreport.com/5-physical-ai-infrastructure-platforms-shaping-robotics-in-2026/)
- LeRobot's own hardware guide covers training speed (about 4x speed-up on 4 GPUs for compute-bound runs) rather than price. Search summary — [LeRobot hardware guide](https://huggingface.co/docs/lerobot/en/hardware_guide)
- NVIDIA: GR00T N models are open and fine-tunable; fine-tuning needs 40 GB+ VRAM (H100 or L40 recommended). Search summary — [NVIDIA GR00T info](https://developer.nvidia.com/isaac/gr00t/llm-info.md)
- NVIDIA synthetic-data blueprints: GR00T-Mimic and Cosmos generate large synthetic trajectory sets from a few human demonstrations; GR00T-Dreams also feeds GR00T training. These are free reference workflows, not a paid service. Search summary — [NVIDIA blog](https://blogs.nvidia.com/blog/isaac-gr00t-blueprint)
- NVIDIA says Microsoft Azure and Nebius are integrating its "Physical AI Data Factory" blueprint for agent-driven synthetic data generation. Search summary; date not confirmed — [NVIDIA newsroom](https://nvidianews.nvidia.com/news/nvidia-and-global-robotics-leaders-take-physical-ai-to-the-real-world)
- NVIDIA announced GR00T 2, Isaac Lab 3.0 and Cosmos 3 (unifying world generation, vision reasoning and action simulation) around CoRL. Search summary; dates not confirmed — [NVIDIA blog](https://blogs.nvidia.com/blog/robotics-simulation-advancements-corl)
- AWS publishes walkthroughs for fine-tuning OpenVLA with LoRA on SageMaker AI and pi0 on SageMaker HyperPod; priced at normal instance rates, no robot-specific fee. Search summary — [AWS OpenVLA](https://aws.amazon.com/blogs/physical-ai/fine-tuning-openvla-on-amazon-sagemaker-ai-with-lora/), [AWS pi0](https://aws.amazon.com/blogs/physical-ai/fine-tuning-%CF%800-pi-zero-for-robotic-manipulation-on-amazon-sagemaker-hyperpod-eks/)

GPU clouds marketing to physical AI (PARTNER/CHANNEL as compute suppliers)
- VESSL Cloud: H100 SXM from $3.19/hour self-serve, per-second billing, reserved capacity from three-month terms with up to 15% off. Search summary — [VESSL](https://vessl.ai/en/use-cases/physical-ai)
- Spheron: H100 $2.39/hour on demand, L40S $0.96/hour (listing dated 2 Nov 2026). Search summary; third-party listing — [Spheron](https://www.spheron.network/blog/deploy-openvla-gpu-cloud/)
- Crusoe and Richtech Robotics both market GPU capacity for physical AI / VLA training on a quote basis. Search summary — [Crusoe](https://www.crusoe.ai/cloud/solutions/physical-ai), [Richtech](https://richtechrobotics.com/ai-compute)
- Spot instances on major clouds beat on-demand by 40-70% if the training loop tolerates pre-emption (blog dated 3 Apr 2026, updated 17 Apr 2026). The same post gives self-run monthly budgets: $0-500 solo researcher, $2-5K small lab, $20-50K enterprise pilot. The company (Robotics Center) does not list a fine-tuning service or price; it sells data "curation engagements" and leased evaluation time on hardware. Opened — [Robotics Center](https://www.roboticscenter.ai/blog/scaling-vla-training-on-a-budget)

Research signal
- JoyNexus (arXiv, submitted 17 Jul 2026, 21 authors, affiliations not shown on the abstract page): "a unified service for multi-tenant VLA supervised fine-tuning, reinforcement learning, and evaluation", with shared resident base models and per-tenant isolation; criticises the "fixed card-hour accounting model" of existing services. It is a preprint evaluated by workload simulation; no evidence of a commercial launch or pricing. Opened — [arXiv 2607.16074](https://arxiv.org/abs/2607.16074)

Possible small players (unverified)
- "Qualia": a search digest described a CLI skill to fine-tune robot foundation models (pi0, GR00T N1.5) on cloud GPUs. The page returned 404 when I tried to open it; existence, pricing and status unverified — [clawhub listing (404)](https://clawhub.ai/qualia-skill)

### Inferences
- Raw compute for a single-task fine-tune is cheap relative to data. At Hugging Face Jobs rates, a run that needs one A100 for 10 hours costs about $25, and one 8x H200 node for 10 hours costs about $400 (arithmetic on the published rates; run lengths are my assumption, not sourced). A service therefore cannot justify its price on GPU time alone; the value has to be in the data, the task setup and the verification.
- Physical Intelligence now owns the "fine-tune pi0/pi0.5 for me" path for its own models, with twelve design partners that are exactly the kind of small deployment-focused robotics companies the proposed service would target. A third party fine-tuning openpi weights competes with the model owner on its own model.
- PI's loop is explicitly real-teleop-data-in. Nothing in the coverage mentions simulation data or a simulation-verified result. That is the visible gap between the Pi API and the proposed service.
- Model-agnosticism (pi0, GR00T, OpenVLA, SmolVLA, ACT, proprietary) is a real differentiator against model owners, each of whom only fine-tunes its own model.

### Gaps
- Pi API pricing, data-format requirements and general-availability date are not public. I did not open the primary announcement at pi.website/blog/api-beta.
- No sourced facts collected on phospho, Trossen, Foxglove, Roboto, Intrinsic, Viam or Formant offering policy fine-tuning; one combined search returned nothing for them. Whether any has a hosted "train" button in late 2026 is unknown from these notes.
- No published per-job price for any managed robot-policy fine-tune was found anywhere.
- Typical GPU-hours for fine-tuning each model family (pi0, GR00T, OpenVLA, SmolVLA, ACT) were not sourced.

## 3. Who does sim-based evaluation or sim-to-real as a service?

### Takeaway
Simulation-based evaluation is a funded commercial category in 2026: Lightwheel (RoboFinals), Antioch ("verifier for physical AI", $40.5M raised), One Robot (YC W2026) and NVIDIA's free Isaac Lab-Arena. All of them stop at "find the failures and optionally emit synthetic data"; none found explicitly returns a retrained customer model.

### Cited Findings
- Antioch (ADJACENT, closest on evaluation): builds a simulation of the customer's hardware, sensors, software and models, calibrates it against real-world data, runs test scenarios to find failures and check fixes; also generates synthetic data for rare failure cases. Customers named: Amazon's Ring, Launchpad Build AI. $32M Series A led by Greylock announced 8 Sep 2026; $8.5M seed April 2026 (seed reportedly valued it at $60M); $40.5M total. Integrates with NVIDIA Omniverse / Isaac Sim / Isaac Lab; uses Nebius compute. Covers drones and ground vehicles as well as manipulators. No pricing. The article does not say it trains or fine-tunes customer models. Opened — [The Next Web](https://thenextweb.com/news/antioch-32m-series-a-greylock-physical-ai-simulation)
- Lightwheel RoboFinals (ADJACENT): a 100-task simulation benchmark across household, factory and retail manipulation, described as an industrial-grade evaluation platform; being developed with Alibaba's Tongyi Qianwen team as a reproducible evaluation loop. Search summary — [Sacra: Lightwheel](https://sacra.com/c/lightwheel)
- Lightwheel co-developed the evaluation and task layers of NVIDIA Isaac Lab-Arena and was invited as a core advisor to the Newton physics engine. Search summary and opened article respectively — [NVIDIA blog](https://blogs.nvidia.com/blog/robotics-simulation-advancements-corl), [Robotics & Automation News](https://roboticsandautomationnews.com/2026/05/19/lightwheel-reports-100-million-in-q1-orders-for-physical-ai-robotics-infrastructure/101698/)
- NVIDIA Isaac Lab-Arena (free alternative): open-source framework for large-scale policy evaluation in simulation, connected to LIBERO and RoboCasa benchmarks, available inside LeRobot. Search summary — [NVIDIA newsroom](https://nvidianews.nvidia.com/news/nvidia-accelerates-robotics-research-and-development-with-new-open-models-and-simulation-libraries)
- One Robot (YC W2026, two people) (ADJACENT, closest on the full loop): customer supplies demonstrations (wrist-camera video synced with joint and gripper data); One Robot trains a learned world model of that task; customers run their VLA policies through it, find failure modes, and generate synthetic trajectories targeting those failures. Example buyer: a team at about 90% reliability needing 99.9%. Pricing and funding not stated; the article speculates usage-based. It says "the VLA retrains on the synthetic data" without saying who does the retraining. Opened; third-party write-up, not the company site — [startuphub.ai](https://www.startuphub.ai/news/claudes-corner-one-robot-yc-w2026)
- Applied Intuition is listed alongside NVIDIA, Scale, LeRobot and Lightwheel as a physical-AI infrastructure platform covering simulation and evaluation, mainly for vehicles, defence, mining and similar. Opened — [The Robot Report](https://www.therobotreport.com/5-physical-ai-infrastructure-platforms-shaping-robotics-in-2026/)
- Academic real-to-sim evaluation is advancing quickly and is open: PolaRiS (RSS 2026) builds sim environments from short video scans, with 600 real and 93,000+ sim rollouts; SimFoundry (June 2026) reports mean Pearson correlation 0.911 with real-world performance across 7 tasks and 5 policy architectures; RobotArena-infinity turns real videos into sim benchmarks. Search summary — [PolaRiS](https://arxiv.org/abs/2512.16881v1), [SimFoundry](https://huggingface.co/papers/2606.28276.md), [RobotArena-infinity](https://arxiv.org/abs/2510.23571v1)
- Several of these sources state the standing problem: simulation has historically shown poor correlation with real-world policy success. Search summary — [RobotArena-infinity](https://arxiv.org/html/2510.23571v1)

### Inferences
- Funded evaluation players use either GPU-rendered Isaac-based sims calibrated on customer data (Antioch, Lightwheel) or learned world models (One Robot). A MuJoCo-based verdict has good physics for contact but weaker visual realism, so vision-based VLA buyers will ask for evidence that a simulation pass predicts real performance. The academic work above is the bar for that evidence (reported sim-real correlation).
- "Simulation-verified" is a selling point competitors already use in other words ("verifier for physical AI", "policy testing"). The differentiator would be delivering the improved model, not the verdict.

### Gaps
- No pricing for any evaluation service was found.
- Whether RoboFinals is sold as a paid service, and to whom, was not confirmed; no named RoboFinals customers found.
- One Robot details come from a third-party article; the company's own site was not checked.
- "SimFoundry" appears both as a Lightwheel product name and as an academic paper title; I did not confirm whether they are the same thing.

## 4. Recent funding and stated business models (2025-2026): where is money flowing?

### Takeaway
Money in 2026 went overwhelmingly to data supply (real and synthetic) and to simulation/evaluation infrastructure, at seed-to-growth sizes from $8M to roughly $145M per round; no funded company was found whose stated model is fine-tuning third-party models as a service.

### Cited Findings
- Aggregate: investors put $47.4B into physical AI across 521 deals in H1 2026, per Tech Funding News as relayed by another outlet. Search summary; second-hand — [SiliconANGLE](https://siliconangle.com/2026/06/17/robotic-teleoperation-data-startup-xdof-launches-70m-funding/)
- Lightwheel: reports conflict. One article gives roughly $145M raised; others give RMB 1B strategic financing with varying leads (government-linked funds, Ant Group, Matrix Partners China) and dates (March to June 2026); ZoomInfo lists a $146M Series A. Amounts and dates are unsettled. Search summary — [Crypto Briefing](https://cryptobriefing.com/lightwheel-raises-145m-robotics-simulation/), [EqualOcean](https://equalocean.com/news/2026031121786), [Jiemian](https://en.jiemian.com/article/14628848.html)
- Lightwheel orders: about $100M in Q1 2026. Opened — [Robotics & Automation News](https://roboticsandautomationnews.com/2026/05/19/lightwheel-reports-100-million-in-q1-orders-for-physical-ai-robotics-infrastructure/101698/)
- Veeda AI $90M (Aug 2026, headline figure). Search summary — [bne IntelliNews](https://www.intellinews.com/slovenian-led-veeda-ai-raises-90mn-to-build-virtual-worlds-for-robots-463446/)
- XDOF $70M (June 2026). Search summary — [SiliconANGLE](https://siliconangle.com/2026/06/17/robotic-teleoperation-data-startup-xdof-launches-70m-funding/)
- Antioch $32M Series A (Sept 2026), $40.5M total. Opened — [The Next Web](https://thenextweb.com/news/antioch-32m-series-a-greylock-physical-ai-simulation)
- Maxinsights $30M seed (Oct 2026). Search summary — [Robotics & Automation News](https://roboticsandautomationnews.com/2026/10/28/maxinsights-raises-30-million-to-build-training-data-platform-for-physical-ai/106432/)
- Ropedia $22M (July 2026). Search summary — [The Robot Report](https://www.therobotreport.com/ropedia-raises-22m-scale-data-collection-training-robots/)
- Midcentury $15M seed; Axis Robotics $12M seed (sponsored source); Physicl $10M seed (Nov 2026); Human Archive $8.2M (May 2026); Embra AI $1M pre-seed. Sources as in section 1 — [Dealroom](https://dealroom.co/news/156725-midcentury-raises-15m-seed-for-physical-ai-training-data/), [TechCrunch](https://techcrunch.com/2026/11/06/physicl-raises-10m-to-make-the-digital-world-real-enough-for-robots/), [Pulse 2.0](https://pulse2.com/human-archive-8-2-million-raised-to-build-training-data-infrastructure-for-physical-ai/amp/)
- Genesis AI $105M seed, July 2025 (older) — [TechCrunch](https://techcrunch.com/2025/07/01/genesis-ai-launches-with-105m-seed-funding-from-eclipse-khosla-to-build-ai-models-for-robots)
- Stated models: Physicl positions as tooling for ongoing synthetic data generation rather than a one-off data provider; Antioch as a verification layer; Physical Intelligence as a hosted model API. Opened — [TechCrunch](https://techcrunch.com/2026/11/06/physicl-raises-10m-to-make-the-digital-world-real-enough-for-robots/), [The Next Web](https://thenextweb.com/news/antioch-32m-series-a-greylock-physical-ai-simulation), [AlphaSignal](https://alphasignal.ai/news/physical-intelligence-opens-its-robot-brain-api-to-outside-teams)

### Inferences
- Investors are funding picks-and-shovels for data and testing, and model owners are funding their own hosted fine-tuning. The middle job (take someone else's model, improve it, hand it back) has no visible funded specialist, which can mean either an opening or that buyers prefer to keep training in-house and buy only inputs.
- The Physicl article's "crowded" and "blurry" framing indicates differentiation among sim-data vendors is already hard a year into the category.

### Gaps
- No revenue figures for any company other than Lightwheel's order number. No disclosed contract sizes.
- Funding for Skild, Bifrost, Parallel Domain and SceniX in 2026 was searched once and not found; not confirmed either way.
- Most round sizes are company-announced and relayed by trade press or aggregators; I did not verify against filings.

## 5. Is anyone explicitly offering "bring your model, we generate sim data and fine-tune it for you"?

### Takeaway
I found no company that explicitly sells this complete bundle (customer's own model, of any family, in; simulation-generated data plus managed fine-tune; simulation-verified model out). The pieces all exist separately, and three players are one step away: Physical Intelligence (hosted fine-tune, own models only, real data only), One Robot (failure-targeted synthetic data against the customer's VLA, retraining ownership unclear), and Lightwheel (sim data plus evaluation plus deployment loop at enterprise scale).

### Cited Findings
- A search for the exact "bring your own model" framing with robot policy fine-tuning and synthetic data returned no company using it. Search result — [search digest pointing to Runway](https://runway.com/product/robotics), [One Robot write-up](https://www.startuphub.ai/news/claudes-corner-one-robot-yc-w2026)
- Physical Intelligence Pi API: customer's data in, PI's model fine-tuned on PI compute, served from PI's gateway. Not bring-your-own-model, no simulation data, no stated verification step. Opened secondary — [AlphaSignal](https://alphasignal.ai/news/physical-intelligence-opens-its-robot-brain-api-to-outside-teams)
- One Robot: customer's demonstrations in, learned world model built, customer's VLA evaluated in it, synthetic trajectories generated for the failures; the write-up says the VLA "retrains on the synthetic data" without saying One Robot performs the retraining. Closest match on shape; differs in using a learned video world model rather than physics simulation and in requiring real demonstrations up front. Opened — [startuphub.ai](https://www.startuphub.ai/news/claudes-corner-one-robot-yc-w2026)
- Lightwheel: sells behaviour/training-data generation, evaluation and a deployment-feedback stage as one loop; no source says it fine-tunes customers' models as a deliverable. Opened — [Robotics & Automation News](https://roboticsandautomationnews.com/2026/05/19/lightwheel-reports-100-million-in-q1-orders-for-physical-ai-robotics-infrastructure/101698/)
- Antioch: tests the customer's models in a calibrated simulation and emits synthetic data for rare failures; does not train customer models per the article. Opened — [The Next Web](https://thenextweb.com/news/antioch-32m-series-a-greylock-physical-ai-simulation)
- Physicl: says it wants to focus on post-training models on difficult edge cases, via data and tooling; whether it runs the training is not stated. Opened — [TechCrunch](https://techcrunch.com/2026/11/06/physicl-raises-10m-to-make-the-digital-world-real-enough-for-robots/)
- Scale AI: fine-tunes policies internally to validate data it sells, not as a customer deliverable. Opened — [The Robot Report](https://www.therobotreport.com/5-physical-ai-infrastructure-platforms-shaping-robotics-in-2026/)
- Runway: open-weight model plus fine-tuning code and hosted inference; fine-tuning is done by the user. Opened — [Runway Robotics](https://runway.com/product/robotics)
- NVIDIA: publishes the whole recipe (GR00T-Mimic / Dreams / Cosmos synthetic data, GR00T fine-tuning, Isaac Lab-Arena evaluation) as free blueprints for teams to run themselves, with cloud partners (Azure, Nebius) integrating the data-factory blueprint. Search summary — [NVIDIA blog](https://blogs.nvidia.com/blog/isaac-gr00t-blueprint), [NVIDIA newsroom](https://nvidianews.nvidia.com/news/nvidia-and-global-robotics-leaders-take-physical-ai-to-the-real-world)
- JoyNexus shows the multi-tenant "post-training service" idea (fine-tune + RL + evaluation behind APIs) is being worked on in research, without evidence of a product. Opened — [arXiv 2607.16074](https://arxiv.org/abs/2607.16074)

Summary classification of every player covered

| Player | What it sells | Class | Public price |
|---|---|---|---|
| Physical Intelligence (Pi API beta) | Hosted fine-tune + inference of its own models on customer teleop data | DIRECT for pi-family; platform risk | None published |
| One Robot (YC W2026) | Learned world-model sim from customer data; policy eval; failure-targeted synthetic data | ADJACENT, nearest in shape | None |
| Lightwheel | Sim assets, synthetic data, RoboFinals evaluation, deployment loop | ADJACENT, strongest incumbent | None; ~$100M Q1 2026 orders |
| Antioch | Calibrated sim testing/verification, synthetic failure data | ADJACENT | None |
| Physicl | Synthetic-data scene tooling (Studio) | ADJACENT | None |
| Veeda AI, NdotLight, Axis Robotics | Virtual environments / synthetic data | ADJACENT | None |
| Scale AI, XDOF, Maxinsights, Ropedia, Human Archive, Midcentury | Real teleop / egocentric data | ADJACENT; possible data PARTNER | None (quote) |
| Robotics Center | Managed teleop collection, hardware leasing | ADJACENT; possible PARTNER for real-robot validation | $2.5k pilot, $7-50 per demo |
| Hugging Face (LeRobot + Jobs) | Open training stack + per-minute GPUs | PARTNER/CHANNEL; also the DIY substitute | $0.40-$40/hour by GPU |
| NVIDIA (GR00T, Isaac Lab-Arena, Cosmos) | Free models, blueprints, eval framework | DIY substitute; ecosystem PARTNER | Free software |
| AWS, VESSL, Spheron, Crusoe, Nebius, Richtech | GPU compute, reference recipes | PARTNER (supplier) | ~$2.4-3.2/hour H100 where listed |
| Runway Robotics | Open-weight action model + hosted inference | ADJACENT (another model to support) | None |
| Applied Intuition | Sim/eval platform for vehicles and machines | ADJACENT, different segment | None |

### Inferences
- The specific bundle appears unoccupied as a named offering, but the gap is narrow and closing from three sides: model owners adding hosted fine-tuning, sim/eval vendors adding failure-targeted data, and NVIDIA giving the recipe away. The defensible parts of the proposed service are model-agnosticism, a physics-simulated pass/fail record per run, and serving small teams that cannot staff the NVIDIA recipe themselves.
- Absence of an explicit offering is weak evidence of unmet demand. An equally consistent reading is that teams who own a policy want to keep training in-house and buy only data and evaluation. None of the sources settles which reading is right.
- The honest claim available to the service is "simulation-verified"; no competitor found claims real-world verification from simulation alone either.

### Gaps
- This is a negative finding from about a dozen searches, not an exhaustive sweep. Small consultancies, Chinese-language offerings and stealth startups could exist and would not show up here.
- I could not verify the "Qualia" managed-fine-tuning listing (404); if real, it would be the nearest thing to a third-party fine-tuning tool for pi0 and GR00T.
- No evidence gathered on willingness to pay for a returned fine-tuned model, or on whether buyers accept a MuJoCo-based verdict for vision-language-action models.
- Companies named in the brief but not researched (Sensei, Micro1, Encord, Labelbox, Claru, Bifrost, Parallel Domain, SceniX, Skild, Foxglove, Roboto, Trossen, phospho, Intrinsic, Viam, Formant) might include a closer match than those listed.
