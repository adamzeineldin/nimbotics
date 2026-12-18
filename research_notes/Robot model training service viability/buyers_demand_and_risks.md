# Demand side and business risks: robot model post-training as a service (state as of 25 Nov 2026)

Reading notes for the report writer:
- "Verified" below means I opened the page or the search tool quoted it; many sources are vendor blogs or secondary news, and I flag that per item.
- Source-quality tags: [P] primary/official, [N] news/trade press, [V] vendor marketing (commercial interest), [R] paid market-research firm (methodology not inspected), [B] individual blog/issue.
- Several pages could not be opened (Sacra chat page is login-walled, f4.fund returned 403). Where I only have a search snippet, I say "snippet only".

---

## 1. Who are the plausible buyer segments, how many exist, and do they train in-house?

### Takeaway
The segments with money (foundation-model labs, funded humanoid makers) train in-house and buy data, not tuning; the segments that lack ML staff (integrators, small OEMs, hobbyists) either have tiny budgets or are now served directly by Physical Intelligence's hosted fine-tuning API (beta, Oct 2026) and by Hugging Face's one-command cloud training. The realistic addressable buyers for a solo vendor are a few hundred small robotics teams and arm makers, plus a large but low-paying hobbyist base.

### Cited Findings
**(a) Humanoid / foundation-model labs**
- Counts of humanoid makers vary by definition: "more than 100 companies developing full-size humanoid robots" (industry analysis); "more than 140" (2026 buyer's guide); China alone "more than 150" (attributed to SCMP); Statista (Jan 2026) counts only 23 China-based and 22 US-based humanoid startups under a narrower definition — [Robotics & Automation News, Sep 2026](https://roboticsandautomationnews.com/2026/09/15/humanoid-robot-shipments-forecast-to-surge-to-26-million-a-year-by-2040/104816/) [N]; [theresarobotforthat guide](https://theresarobotforthat.com/blog/humanoid-robot-companies-2026-complete-guide/) [B]; [Statista chart](https://www.statista.com/chart/35780) [R]. Snippets only.
- Scale AI's robotics page lists Physical Intelligence, Generalist, Cobot and Dyna as data customers, i.e. the leading model labs buy *data collection/annotation*, and do training themselves — [Scale robotics page](https://scale.com/robotics) [V]; [Scale blog](https://scale.com/blog/physical-ai) [V].
- CB Insights maps 70+ companies in physical-AI data infrastructure, models and observability, and concludes proprietary training data is the key competitive advantage, with leaders securing it by acquisition — [CB Insights market map](https://cbinsights.com/research/the-physical-ai-models-market-map/) [R], snippet only.
- Wayve CEO Alex Kendall (Aug 2026): data infrastructure and simulation will likely be shared across the industry, "but each embodiment will need its own post-training" — [TechCrunch, 26 Aug 2026](https://techcrunch.com/2026/08/26/robot-brain-builders-are-pushing-out-of-their-gpt-2-era/) [N]. This is the strongest single quote supporting the existence of a post-training need.
- Genesis AI raised a $105M seed in 2026; its co-founder argues hardware and AI must be co-designed and that robots that succeed "only 80% of the time offer little customer value" — same [TechCrunch article](https://techcrunch.com/2026/08/26/robot-brain-builders-are-pushing-out-of-their-gpt-2-era/) [N].

**(b) Mid-size OEMs and arm makers**
- The Robot Report directory lists 344 industrial robot makers and 350 integrators; a 2025 article gives "more than 343" manufacturers and "over 347" integrators; an April 2026 piece says the integrator layer is still hard to map (no census) — [Robot Report directory](https://www.therobotreport.com/the-robot-reports-global-directory-and-map-exceeds-4000-entries/) [N]; [Robot Report, integrator layer](https://www.therobotreport.com/over-500k-robots-installed-last-year-integrator-layer-still-hard-map/) [N]. Snippets only.
- Universal Robots chose to partner with Scale AI (Mar 2026) to integrate Scale's Physical AI Data Engine into UR robots — a large OEM solving "model works on our hardware" via a big data vendor, not a small tuner — [Scale blog](https://scale.com/blog/scale-ai-universal-robots-physical-ai) [V].
- NVIDIA and Hugging Face integrated GR00T N1.7 and Isaac Teleop into LeRobot (Jul 2026), giving OEMs a free collect -> fine-tune -> deploy -> evaluate path — [HF/NVIDIA blog](https://huggingface.co/blog/nvidia/nvidia-isaac-teleop-and-gr00t17-in-lerobot) [P].

**(c) Integrators and automation startups**
- Physical Intelligence's Pi API beta (announced 13-14 Oct 2026) targets exactly this segment: early users named are Almond, Actor, Argon Robotics, Chef Robotics, Deft, Dream Machines, Formic Robotics, Foundry, Frontier Machines, General Instinct, Omakase and Yondu, across heavy equipment, food prep, manufacturing and dual-arm robots. Almond reportedly got a deburring task working "after four days of iteration". Pricing undisclosed; access by application — [The AI Insider, 14 Oct 2026](https://theaiinsider.tech/2026/10/14/physical-intelligence-opens-pi-api-beta-for-robot-model-training-and-deployment/) [N, based on PI's own claims]; [Unite.AI](https://unite.ai/physical-intelligence-opens-pi-api-beta-for-robot-foundation-models) [N].
- Robotics companies deploying in the field hire forward-deployed engineers (Dexterity, Field AI, Standard Bots, Formant, Physical Intelligence all had open FDE roles), i.e. customers expect on-site integration work, not just a returned checkpoint — [Dexterity posting](https://jobs.lever.co/dexterity/5005c9a7-4014-4ccb-8d13-c109951f9097) [P]; [Field AI posting](https://jobs.lever.co/field-ai/6fc39622-b8e9-4aab-804a-b5fc61549dc0) [P]; [Standard Bots posting](https://jobs.generalcatalyst.com/companies/standard-bots/jobs/94606391-staff-forward-deployed-engineer) [P].

**(d) University labs and hobbyists (LeRobot / SO-100 / SO-101)**
- SO-101 arm costs $100 to about $500 depending on supplier (Apr 2025) — [TechCrunch, 28 Apr 2025](https://techcrunch.com/2025/04/28/hugging-face-releases-a-3d-printed-robotic-arm-starting-at-100) [N].
- One third-party kit seller (Vassar Robotics, YC X25) sold out a run of 120 units at $219 (2025) — [HN launch thread mirror](https://hn.svelte.dev/item/44240302) [P/B]. This is one vendor's batch, not a market total.
- LeRobot now trains in the cloud with one flag: `lerobot-train --job.target=<flavor>` submits to Hugging Face Jobs, "billed by the second, without owning a GPU"; default timeout 48h — [LeRobot compute hardware guide](https://huggingface.co/docs/lerobot/main/hardware_guide) [P].
- SmolVLA fine-tune: about 20k steps, roughly 4-5 hours on one A100; needs about 10-16 GB VRAM (L4/A10G class is enough); about 50 episodes recommended as a start — [LeRobot SmolVLA docs](https://huggingface.co/docs/lerobot/smolvla) [P].
- phospho (YC) already sells to this exact segment: open-source toolkit for SO-100/SO-101/Unitree Go2, with a PRO subscription reported at about EUR 35/month that unlocks cloud training — [YC company page](https://www.ycombinator.com/companies/phospho) [P]; price from a third-party directory, unconfirmed: [startup-seeker](https://startup-seeker.com/company/phospho~app) [B].
- A vendor blog's budget archetypes: solo researcher $0-500/month compute (one 3090/4090), small lab $2,000-5,000/month, enterprise pilot $20,000-50,000/month (reserved H100) — [Robotics Center, Apr 2026](https://www.roboticscenter.ai/blog/scaling-vla-training-on-a-budget) [V].

**(e) Non-arm robots**
- Pi API early users include autonomous heavy equipment; Bedrock (autonomous excavators) and Gritt (solar farms) are cited as task-specific deployers — [The AI Insider](https://theaiinsider.tech/2026/10/14/physical-intelligence-opens-pi-api-beta-for-robot-model-training-and-deployment/) [N]; [TechCrunch](https://techcrunch.com/2026/08/26/robot-brain-builders-are-pushing-out-of-their-gpt-2-era/) [N].

### Inferences
- Segment (a) is not a buyer of tuning: these labs' core competence is training. They buy data and sim tools. Selling them "we tune your model" is implausible; selling them evaluation or sim data is conceivable but they have in-house sim teams.
- Segment (b)/(c) is where "no ML team, need a model on my hardware" is real, but as of Oct 2026 Physical Intelligence serves the high end of it directly with a hosted product and named customers, and Scale/UR covers large OEMs. What remains is OEMs/integrators who want open weights they own (not hosted inference), niche embodiments, or lower price.
- Segment (d) is numerous but spends tens of dollars: a SmolVLA fine-tune is a few GPU-hours (single-digit to low tens of dollars of rented compute by my estimate; no priced source found) and is now a single CLI flag. A fixed-price fine-tune service here competes with a EUR 35/month subscription and a free command.
- Segment (e) is the least crowded but least suited to arm-centric VLAs and needs domain-specific sim assets; no evidence found of them paying third parties for policy tuning.
- Rough count of plausible paying organisations for a small vendor: low hundreds worldwide (hundreds of arm makers and integrators, of which only a fraction are doing learned policies). This is my estimate, not a sourced figure.

### Gaps
- No reliable count of LeRobot users, SO-100/101 units shipped or Discord size was found.
- No data on what share of integrators are experimenting with learned policies at all.
- No sourced figures on in-house ML tooling by named OEMs (Franka, Trossen, Unitree, AgileX).

---

## 2. What do robotics companies pay for data and training today?

### Takeaway
Data collection is priced in the thousands to hundreds of thousands of dollars per task; compute for a fine-tune is priced in tens to low hundreds of dollars. The money and the pain are in data and evaluation, not in the GPU job, which caps what a "we run the fine-tune" service can charge unless it also supplies the data.

### Cited Findings
- Vendor price sheet (Mar 2026): managed pilot of 50 quality-filtered demos $2,500; 500-episode single-task managed project $8,000-15,000; per-demo managed price $50 (at 50 demos) falling to $16 (500), $10 (2,000), $7 (5,000); "production dataset (500+ demos incl. hardware, labour, post-processing)" $50,000-200,000 in-house; trained teleoperator $25-50/hour; engineering pipeline setup $5,000-15,000; re-collection typically 30-50% of original budget. The page's own figures are internally inconsistent (in-house range vs managed range) — [Robotics Center, 31 Mar 2026](https://roboticscenter.ai/blog/robot-data-collection-cost) [V, the author sells these services].
- Teleop hardware: minimal OpenArm rig $6,000-10,000; UR5e with commercial teleop $60,000-80,000 — same [Robotics Center page](https://roboticscenter.ai/blog/robot-data-collection-cost) [V].
- Throughput: 8-12 usable episodes/hour for a novice, 25-40 once trained, 1-3/hour for dexterous bimanual; 20-30% of episodes discarded in QA (secondary summaries of vendor posts) — [Robotics Center](https://roboticscenter.ai/blog/robot-data-collection-cost) [V]; yield claim "eight hours of raw collection typically yields only two to four hours of training-grade data" — [TELUS Digital](https://www.telusdigital.com/insights/data-and-ai/article/training-data-yield-rate-physical-ai) [V].
- Scale AI reportedly collected 100,000+ production hours of robot data (secondary source, garbled excerpt) — [Tectonic Defense](https://www.tectonicdefense.com/scale-ai-dives-into-physical-ai/) [N, weak].
- Shaip says it scaled one physical-AI collection programme to 5,000 valid hours per month — [Shaip press](https://www.shaip.com/press-coverage/shaip-scales-single-physical-ai-collection-program-to-5000-valid-hours-per-month/) [V], snippet only.
- Compute requirements: GR00T fine-tuning needs at least 40 GB VRAM (L40/A100/H100) — [NVIDIA GR00T docs](https://docs.nvidia.com/learning/physical-ai/gr00t-e2e-workflow/latest/real-robot-workflow/real-fine-tuning-and-leapp.html) [P]. OpenVLA (7B) LoRA fine-tune runs on 4x L40S instead of 8x A100-80GB for full fine-tuning — [AWS Physical AI blog](https://aws.amazon.com/blogs/physical-ai/fine-tuning-openvla-on-amazon-sagemaker-ai-with-lora/) [P/V]. A LoRA fine-tune on a 24 GB card is estimated at $50-150 — [Robotics Center tutorial](https://www.roboticscenter.ai/learn/fine-tune-vla-model) [V], snippet only.
- One practitioner reported about five days on an A100 for 200,000 steps of pi0-FAST — [personal blog/portfolio](https://ryan-donald.github.io/portfolio/1.2-SO-ARM101-VLA/) [B], snippet only (attribution to this specific page is from a search summary and may be to a neighbouring result).
- Vendor claim from 100+ fine-tunes: "The scarce resource is almost never FLOPs — it is clean, well-labeled, well-bucketed demonstration data"; the majority of failed fine-tunes trace to bad episode boundaries, inconsistent action normalisation, camera drift and mislabelled success flags; going from 300 to 600 curated demos beats going from a 1B to a 7B model; at least 50 real-robot rollouts are needed per evaluation and a 5-point gap over 50 trials is noise — [Robotics Center, Apr 2026](https://www.roboticscenter.ai/blog/scaling-vla-training-on-a-budget) [V].
- Flexion CEO Nikita Rudin (ex-NVIDIA Isaac Lab): humanoid companies raised billions in 18 months, much of it paying people to teleoperate; teleop datasets are "over 100,000 times smaller" than LLM/vision corpora; argues for RL in simulation instead — [The Robot Report, 19 Jul 2026](https://www.therobotreport.com/how-to-avoid-teleoperation-trap-robotics-development/) [N, opinion by a sim/RL vendor].

### Inferences
- A buyer who today pays $8k-15k for 500 real demos of one task might pay low thousands for a sim-generated dataset plus tune *if* it measurably reduces the real demos needed. The evidence for that reduction exists in papers (see section 8) but is task-specific.
- Pure compute resale has no margin story: the customer can see that the job costs $50-150 of GPU.
- The failure causes listed (normalisation, episode boundaries, camera drift) are data-engineering problems. A service that diagnoses these is selling expertise, which is consulting, and is hard for a founder without real-robot deployment experience to deliver credibly.

### Gaps
- No public contract values for humanoid data factories or named data-collection deals were found; no authoritative per-hour teleop benchmark exists (all figures are vendor-authored).
- No public data on typical ML infra spend at mid-size robotics companies.
- No current per-hour prices for HF Jobs, Modal or Qualia were retrieved in this pass.

---

## 3. What happened to the LLM fine-tuning-as-a-service analogues?

### Takeaway
None became a durable standalone business: the best outcomes were acquisitions into compute or data platforms (OpenPipe -> CoreWeave, Predibase -> Rubrik) at small headcount, and in 2026 OpenAI began winding down its own self-serve fine-tuning because better base models reduced the need. The lesson for robotics is that "bring your model, we tune it" tends to be a feature of a compute or model platform, and is exposed to base-model improvement.

### Cited Findings
- CoreWeave announced the acquisition of OpenPipe on 3 Sep 2025; terms undisclosed; about ten employees per LinkedIn; follows CoreWeave's purchase of Weights & Biases — [TechCrunch, 3 Sep 2025](https://techcrunch.com/2025/09/03/coreweave-acquires-agent-training-startup-openpipe/) [N]; [CoreWeave release](https://coreweave.com/news/coreweave-to-acquire-openpipe-leader-in-reinforcement-learning) [P]; [GeekWire](https://geekwire.com/2025/coreweave-to-acquire-openpipe-a-seattle-area-reinforcement-learning-startup/) [N].
- OpenPipe had raised only $6.7M (seed Mar 2024, Costanoa, YC S23). By acquisition it had repositioned from supervised fine-tuning toward reinforcement learning for agents (open-source ART framework as funnel). Sacra's analysis: GPU-heavy cost structure needing high utilisation for workable margins; headwinds were model labs and hyperscalers bundling native fine-tuning and open-source tools (Unsloth, Axolotl, HF AutoTrain) lowering the barrier; "the infrastructure abstraction is replicable"; durability would depend on workflow stickiness and accumulated data, not the training library. Revenue not disclosed — [Sacra OpenPipe profile](https://sacra.com/c/openpipe) [R].
- Rubrik announced it would acquire Predibase in June 2025; price not disclosed by Rubrik, press reports range from $100M+ to as high as $500M; Predibase to run as a standalone unit — [SiliconANGLE, 25 Jun 2025](https://siliconangle.com/2025/06/25/rubrik-acquires-llm-tooling-startup-predibase-reported-100m/) [N].
- FinetuneDB was acquired by Opper AI in Sep 2025 — [CB Insights compare page](https://www.cbinsights.com/compare/finetunedb-vs-lamini) [R], snippet only.
- Lamini (raised $25M Series A, May 2024): no confirmed acquisition or shutdown found. A third-party page reports the co-founder/CEO now lists a VP role at AMD and that the marketing site did not load while docs did — single secondary source, unconfirmed — [eesel.ai explainer, 2026](https://www.eesel.ai/blog/lamini-ai) [B]; funding: [Lamini blog](https://lamini.ai/blog/series-a) [P].
- OpenAI posted a deprecation notice in early May 2026 phasing out self-serve fine-tuning: new organisations blocked, inactive customers lose access, no new fine-tuning jobs for anyone after January 2027. Stated reason: newer base models follow instructions better and "Prompt-based approaches are now cheaper and faster". The same article argues effort is moving from retraining to evaluation, context handling and orchestration — [Tessl, 20 May 2026](https://tessl.io/blog/openai-shutting-fine-tuning-signals-for-enterprise-ai) [N/V].

### Inferences
- Pattern: (1) start as generic fine-tuning, (2) margin squeezed between GPU cost and free tooling, (3) pivot to a higher-level workflow (RL for agents, eval, serving), (4) get acquired by a company that wants the workload on its compute or the governance story. No example found of a fine-tuning service reaching scale independently.
- Robotics differs in one helpful way and one harmful way. Helpful: robot base models are far from "good enough zero-shot", and per-embodiment post-training is still expected (Kendall quote, section 1), so the "base models made tuning unnecessary" outcome is further off. Harmful: the model owners (Physical Intelligence, NVIDIA, Hugging Face) bundled fine-tuning in 2026, earlier in the market's life than OpenAI did for LLMs.
- The surviving value in LLM-land moved to evaluation and data. The robotics analogue of that is sim evaluation and data generation — which is closer to what the founder's existing simulation product does than GPU job running is.

### Gaps
- No verified revenue, margin or customer-count numbers for OpenPipe, Predibase, Lamini or Together's fine-tuning line.
- Together AI's fine-tuning business specifically was not researched in this pass.
- Lamini's actual status needs a primary source.

---

## 4. Services vs product: do early robotics-AI startups succeed starting high-touch?

### Takeaway
Forward-deployed, high-touch work is the norm among funded robotics-AI companies in 2026, but I found no documented case of a solo, bootstrapped consultancy in robot learning productising successfully; the evidence is job postings and analogies, not outcomes.

### Cited Findings
- Dexterity, Field AI, Standard Bots, Formant, Roboto AI and Physical Intelligence all advertise forward-deployed engineer roles; Standard Bots' posting explicitly asks FDEs to "generalize what you learn on site into product capabilities" — [Standard Bots posting](https://jobs.generalcatalyst.com/companies/standard-bots/jobs/94606391-staff-forward-deployed-engineer) [P]; [Dexterity](https://jobs.lever.co/dexterity/5005c9a7-4014-4ccb-8d13-c109951f9097) [P]; [Roboto AI](https://jobs.lever.co/unusual/3f8fc78b-2fec-4889-83e2-a28eb0213ab1) [P]; [Physical Intelligence FDE role](https://www.indexventures.com/startup-jobs/physical-intelligence/forward-deployed-robotics-engineer-3/) [P].
- Physical Intelligence's recommended cycle for API customers is collect demos, fine-tune, test on hardware, study failures, repeat — a loop that requires hands on the customer's robot — [The AI Insider](https://theaiinsider.tech/2026/10/14/physical-intelligence-opens-pi-api-beta-for-robot-model-training-and-deployment/) [N].
- Developer-tool analogy outside robotics: Browserless reached about $4M ARR with under 10 people, first customers from answering GitHub issues and Stack Overflow questions (general software, not robotics) — [search summary of podcast listing](https://pocketcasts.com/podcast/the-saas-podcast-ai-growth-product-market-fit-for-saas-founders/772437b0-1d9b-0132-b2f6-5f4c86fd3263/bootstrapped-saas-200-customer-to-4m-arr-solo/23ec2f18-5a3c-4ea0-89c0-13606208d1fa) [B], snippet only.

### Inferences
- The iteration loop for a tuned policy runs through the physical robot. A remote, sim-only vendor can run the training half of the loop but not the test-on-hardware half, so "return a simulation-verified model" covers only part of what customers must do before deployment.
- Services-first is feasible for learning the customer's problem, but a student founder with no sales network and no physical lab has weak credibility for high-touch robotics consulting. Community-led distribution (answering LeRobot issues, publishing reproducible tunes) is the more plausible entry.

### Gaps
- No case studies or revenue data found on robotics-AI companies that began as consultancies and productised.
- No founder interviews on services-led go-to-market in robot learning were found.

---

## 5. Customer trust and IP: would companies hand over weights and robot models?

### Takeaway
The established pattern in LLM fine-tuning is to run inside the customer's own cloud account or VPC so data and weights never leave; a small unknown vendor asking for proprietary weights and CAD will meet resistance from anyone beyond hobbyists and open-model users. Running in the customer's cloud account or shipping a local tool is the expected answer.

### Cited Findings
- Predibase offers deployment of its fine-tuning and serving stack inside the customer's VPC on AWS/Azure/GCP — [Predibase VPC page](https://predibase.com/predibase-virtual-private-cloud) [V]; Rubrik markets this as a differentiator — [Rubrik blog, Aug 2025](https://www.rubrik.com/blog/ai/25/not-your-average-vpc-secure-ai-in-your-private-cloud-with-direct-ingress) [V].
- OpenPipe's enterprise plans add on-premises deployment and custom SLAs — [Sacra](https://sacra.com/c/openpipe) [R].
- TrueFoundry advertises VPC, on-prem or air-gapped training where "no data leaves" the customer's domain; Rackspace sells fine-tuning inside the customer's governed environment — [TrueFoundry](https://truefoundry.com/training-fine-tuning) [V]; [Rackspace](https://www.rackspace.com/de/ai/fine-tuning-as-a-service/) [V].
- Counter-example in robotics: Physical Intelligence's API has customers upload their robot data to PI and (per coverage) run inference through PI's hosted gateway; a dozen named companies accepted this from a well-funded, well-known lab — [The AI Insider](https://theaiinsider.tech/2026/10/14/physical-intelligence-opens-pi-api-beta-for-robot-model-training-and-deployment/) [N].

### Inferences
- Companies will send data to a famous lab with a unique model; they are much less likely to send proprietary weights to a one-person vendor. For open base models (SmolVLA, ACT, openpi, GR00T N1.7) the weights are not secret, so the sensitive items are the demonstration data, task details and unreleased robot CAD/MJCF.
- The founder's existing local Mac-app engine is an asset here: a "runs on your machine / your cloud account" design avoids the custody problem. A hosted service on the vendor's Modal account does not.
- Expect NDAs and a data-processing agreement even for small pilots; a student sole trader may struggle with vendor onboarding at larger OEMs.

### Gaps
- No direct evidence (surveys, quotes) of robotics companies refusing or accepting small vendors on IP grounds.
- Contract language on weight ownership at Pi API, Qualia or phospho was not retrieved.

---

## 6. What do robotics engineers say is the biggest pain point in 2026?

### Takeaway
Data (quantity, quality, consistency) and trustworthy evaluation are named far more often than training infrastructure; nobody in the sources complains that running the fine-tune job is the hard part. Integration/software complexity tops the one large survey found.

### Cited Findings
- QNX/OnePoll survey of 1,000 robotics developers (fieldwork Feb-Mar 2026): 27% named software architecture and integration as the biggest performance bottleneck vs 16% hardware; 42% cite integration complexity as the biggest software challenge; top planned investments are AI-driven decision-making and cybersecurity (51% each) — [The Robot Report](https://www.therobotreport.com/software-becoming-biggest-bottleneck-physical-ai-innovation-finds-qnx/) [N]; [QNX report](https://qnx.software/en/reports/inside-the-robot) [V, vendor-commissioned, did not ask about data vs eval vs training].
- TechCrunch (Aug 2026) reports a lack of high-quality training data as the core obstacle; a vendor booth called it "the robotics data crisis"; Antioch's founder says the field is in its "GPT-2 era" and needs more data and compute; Foxglove's CEO doubts a ChatGPT moment because physical distribution is hard — [TechCrunch, 26 Aug 2026](https://techcrunch.com/2026/08/26/robot-brain-builders-are-pushing-out-of-their-gpt-2-era/) [N].
- a16z podcast (Fei-Fei Li, Yunzhu Li): robots need data for both training and evaluation, and collecting it in real environments is "slow, expensive and risky"; simulation, physics, learning and real data all feed the flywheel — [summary of a16z podcast](https://dev.to/jackm_345442a09fb53b/fei-fei-li-is-solving-the-hardest-problem-in-robotics-world-labs-with-a16z-podcast-insight-5fm0) [B, secondary]. a16z essay "Frontier Systems for the Physical World" (Apr 2026) — [a16z](https://a16z.com/frontier-systems-for-the-physical-world/) [P, opinion].
- Bessemer: data infrastructure is "a core competitive advantage", not a back-office function — [Bessemer](https://bvp.com/atlas/bessemer-predicts-robotics-and-physical-ai) [P, opinion], snippet only. Generation IM says it invests in the software "picks and shovels" of physical AI, including data, testing infrastructure and simulation — [Generation IM](https://www.generationim.com/our-thinking/roadmap-series/how-physical-world-ai-could-reshape-our-economy/) [P, opinion], snippet only.
- Practitioner reports: "data collection was, by far, the most tedious part"; improvement came from "more consistent data", not more data — [Are VLAs overhyped? first results on a real robot, Apr 2026](https://justintiensmith.github.io/vla-research/2026/04/10/are-vlas-overhyped-first-results-on-a-real-robot.html) [B]; [Correll Lab, fine-tuning SmolVLA](https://medium.com/correll-lab/fine-tuning-smolvla-for-new-environments-code-included-af266c56d632) [B]. Snippets only; attribution of each quote to a specific post is from a search summary.
- LeRobot GitHub issue: training loss converges and plots look fine, yet evaluation gives 0% success; user also questions transfer of smolvla_base (pretrained on SO-100/101) to a different arm — [lerobot issue #2259](https://github.com/huggingface/lerobot/issues/2259) [B/P].
- Vendor advice: "Spend on evaluation rigor before adding compute" — [Robotics Center](https://www.roboticscenter.ai/blog/scaling-vla-training-on-a-budget) [V].

### Inferences
- Ranking by frequency in sources: (1) data collection/quality, (2) evaluation that predicts real behaviour, (3) integration/deployment, (4) sim asset setup, (5) training infra. The proposed service's most visible component (running fine-tunes on rented GPUs) addresses the lowest-ranked pain.
- The "trains fine, 0% success, no idea why" failure is a concrete, recurring pain that a simulation product recording every run could address as an evaluation/diagnosis offering.

### Gaps
- No survey found that directly ranks data vs sim setup vs evaluation vs training vs deployment.
- No Hacker News, Reddit or X threads were retrieved (search returned blogs instead); LeRobot Discord content is not indexable.

---

## 7. Market size estimates

### Takeaway
Published estimates put robot training data at roughly $0.5-1B in 2025 growing to $8-10B by 2030-2032, but all come from paid-report sellers or vendors with unknown methodology; treat them as order-of-magnitude only. None sizes "post-training as a service" specifically.

### Cited Findings
- "Global Robotic Datasets" market: $1,008M in 2025 to $9,595M in 2032, 38.2% CAGR — [LP Information via MarketResearch.com](https://www.marketresearch.com/LP-Information-Inc-v4134/Global-Robotic-Datasets-Growth-Status-44865356/) [R, low-transparency report mill].
- Vendor blog: about $500M in 2025, "analyst forecasts" of $8B by 2030, and a $2.4B TAM for robot training data by 2028 — [Robotics Center](https://roboticscenter.ai/blog/future-of-robot-data-market-2026) [V, sells data collection].
- Broader "physical AI" market: $0.89B to $15.28B, 2025-2032, 47.2% CAGR — [MarketsandMarkets](https://www.marketsandmarkets.com/ResearchInsight/physical-ai-market-outlook.asp) [R], snippet only.
- Funding context: global robotics VC funding reached $55B in 2026 (Dealroom via Prosus, Aug 2026); PitchBook Q1 2026 record quarter of $16.3B across 492 deals — [Prosus Ventures robotics report, Aug 2026](https://www.prosus.com/~/media/Files/P/prosus-corp-v2/documents/prosus-ventures-robotics-report-aug-2026.pdf) [P/R], snippet only; PitchBook figure from search summary, original not opened.
- Counter-signal: Unitree listed at a $66B valuation and then lost nearly half its value in one week (Aug 2026) — [TechCrunch](https://techcrunch.com/2026/08/26/robot-brain-builders-are-pushing-out-of-their-gpt-2-era/) [N].

### Inferences
- The spend is real but concentrated: a small number of well-funded labs account for most data purchasing, and they buy from Scale-class vendors.
- The definitional spread (does it include synthetic data, annotation, software?) means the figures cannot be used to size a sim-based tuning service. A bottom-up estimate (number of teams x price) is the only honest approach; with a few hundred plausible teams at low thousands of dollars each, the near-term serviceable market for a solo vendor is in the hundreds of thousands to low millions of dollars per year. That is my estimate, not sourced.

### Gaps
- No independent, methodology-transparent market sizing found.
- No sizing of simulation/synthetic robot data separately from teleoperation data.

---

## 8. Key risks

### Takeaway
The largest risk is already realised: the model owners and the dominant open-source framework shipped the fine-tuning workflow themselves during 2026. The second is technical: a model verified only in simulation is not what customers are paying to get, and sim-to-real evidence supports sim data as a supplement to real demos, not a replacement.

### Cited Findings
**Platform owners giving it away / bundling**
- Physical Intelligence Pi API beta (Oct 2026): upload data, PI fine-tunes pi0/pi0.5-class models on its compute and serves inference; PI says its latest API model "improves data efficiency during fine-tuning" — [The AI Insider](https://theaiinsider.tech/2026/10/14/physical-intelligence-opens-pi-api-beta-for-robot-model-training-and-deployment/) [N].
- Hugging Face Jobs integration in LeRobot: cloud training with a single flag, per-second billing — [LeRobot docs](https://huggingface.co/docs/lerobot/main/hardware_guide) [P].
- NVIDIA GR00T N1.7 in LeRobot with an end-to-end collect/fine-tune/deploy/evaluate workflow (Jul 2026) — [HF/NVIDIA blog](https://huggingface.co/blog/nvidia/nvidia-isaac-teleop-and-gr00t17-in-lerobot) [P].
- AWS publishes reference pipelines for fine-tuning OpenVLA (SageMaker, LoRA) and pi0 (SageMaker HyperPod) — [AWS OpenVLA post](https://aws.amazon.com/blogs/physical-ai/fine-tuning-openvla-on-amazon-sagemaker-ai-with-lora/) [P/V]; [AWS pi0 post](https://aws.amazon.com/blogs/physical-ai/fine-tuning-%CF%800-pi-zero-for-robotic-manipulation-on-amazon-sagemaker-hyperpod-eks/) [P/V].
- Direct startup competitors already exist: Qualia ("research-driven VLA cloud infrastructure provider") fine-tunes pi0, pi0.5, GR00T N1.5, ACT, SmolVLA and SARM reward models on cloud GPUs via a CLI/skill — [ClawHub listing](https://clawhub.ai/qualia-skill) [V]; [f4.fund profile](https://f4.fund/startups/qualiastudios) [B, page returned 403, snippet only]. phospho sells cloud training to SO-100/101 users — [YC](https://www.ycombinator.com/companies/phospho) [P]. NormaCore pairs fleet data capture with VLA training on Nebius — [Nebius customer story](https://nebius.com/customer-stories/normacore) [V], snippet only.
- Research systems for multi-tenant VLA post-training are being published (JoyNexus, Jul 2026; AgiBot SOP online post-training, Jan 2026), signalling large players building this in-house — [JoyNexus](https://huggingface.co/papers/2607.16074) [P]; [AgiBot SOP](https://arxiv.org/html/2601.03044) [P].

**Base models needing less tuning**
- OpenAI's stated reason for ending fine-tuning (better base models make it unnecessary) is the precedent — [Tessl](https://tessl.io/blog/openai-shutting-fine-tuning-signals-for-enterprise-ai) [N].
- Against that, in robotics as of Aug 2026: end-to-end learning for specific tasks "has not yet produced reliable commercial products" and general-purpose robots remain far off; each embodiment is expected to need post-training — [TechCrunch](https://techcrunch.com/2026/08/26/robot-brain-builders-are-pushing-out-of-their-gpt-2-era/) [N].

**Sim-to-real validity of the core promise**
- pi0.5 on an ALOHA-AgileX task: 10 real demos alone gave 20% success; 10 real + 250 simulated trajectories gave 55% (single task, single robot, authors' own result) — [arXiv 2606.10366](https://arxiv.org/html/2606.10366) [P] (attribution to this ID is from a search summary; verify before quoting).
- RL-based sim-real co-training reports consistent gains over real-only fine-tuning on OpenVLA and pi0.5 across four real tabletop tasks (e.g. +24% on OpenVLA) — [arXiv 2602.12628](https://arxiv.org/abs/2602.12628) [P].
- Fine-tuning in simulation improves sim-real correlation but "this benefit is not monotonic with data scale" (Jun 2026 paper); another paper notes the sim-to-real gap "is rarely quantified" — search summary of 2026 arXiv results, e.g. [arXiv 2603.22876](https://arxiv.org/html/2603.22876) [P]; exact paper for each quote not confirmed.
- Evaluation needs at least 50 real-robot rollouts to distinguish policies — [Robotics Center](https://www.roboticscenter.ai/blog/scaling-vla-training-on-a-budget) [V].

**Liability**
- ISO 10218 was revised in 2025 (US: ANSI/A3 R15.06-2025), clarifying manufacturer vs integrator roles; safety evaluation must cover the whole application, and must be repeated when the AI model, software or task changes — [A3 2026 standards update](https://www.automate.org/blogs/2026-robot-safety-standards-update-what-manufacturers-and-integrators-need-to-know) [P/N]; [Intertek](https://assuranceinaction.intertek.com/post/102ksxe/iso-10218-update-what-it-means-for-robotic-safety-and-compliance) [V].
- Legal commentary: if a robot errs because of an AI system, "the manufacturer, the software developer, the system integrator and the employer" could each be held liable; advisers recommend contractual liability caps and clarity on who bears model-failure risk — [MLT Aikins, 2026](https://www.mltaikins.com/insights/connected-robots-connected-risk-robotics-liability-considerations/) [P, law-firm commentary, Canada]; [IMA](https://imacorp.com/?p=25159) [V].

**Model licences**
- GR00T N1.7: code Apache 2.0, weights under the NVIDIA Open Model License with commercial use permitted; N1.5/N1.6 were non-commercial; every checkpoint loads the gated Cosmos-Reason2-2B backbone — [NVIDIA GR00T info](https://developer.nvidia.com/isaac/gr00t/llm-info.md) [P]; [NVIDIA forum on earlier licence](https://forums.developer.nvidia.com/t/clarification-on-gr00t-license-for-commercial-use/338679) [P]; [HF discussion](https://huggingface.co/nvidia/GR00T-N1.7-3B/discussions/1) [B].
- A vendor notes pi0 has "heavier compute and licensing costs" than OpenVLA — [Robotics Center](https://www.roboticscenter.ai/blog/scaling-vla-training-on-a-budget) [V] (vague; not a licence citation).

**GPU cost exposure**
- Fine-tuning businesses have "GPU-heavy training and inference that require high utilization to keep margins workable" — [Sacra on OpenPipe](https://sacra.com/c/openpipe) [R]. Spot instances are 40-70% cheaper if training tolerates pre-emption — [Robotics Center](https://www.roboticscenter.ai/blog/scaling-vla-training-on-a-budget) [V].

### Inferences
- Reasons this would fail, in order of weight: (1) the workflow is free or bundled by HF, NVIDIA and PI; (2) the buyers with budgets want real-robot success, and a sim-only vendor cannot close the loop; (3) no sales network into OEMs/integrators, who buy on trust and references; (4) hobbyists will not pay more than tens of dollars; (5) MuJoCo-rendered images are visually far from real cameras, which matters more for VLAs than for state-based policies (my technical judgement, not sourced); (6) fixed-price jobs on per-second GPUs expose the vendor to reruns — a failed or diverged tune is the vendor's cost.
- GPU exposure is manageable at SmolVLA/ACT scale (hours on a single mid GPU) and material at pi0/GR00T scale (40 GB+ cards, potentially days). Pay-per-job serverless (Modal-style) avoids idle cost but not rerun cost.
- Liability: a vendor returning a "verified" model invites reliance. Wording matters: "simulation-verified" with explicit no-warranty-for-hardware terms, and never selling into safety-rated applications, is the minimum. A sole trader has unlimited personal exposure unless incorporated and insured.
- Licence dependence is real but currently favourable for GR00T N1.7; any tuned-weights delivery inherits the base model's licence, and gated backbones mean the customer must accept terms themselves.

### Gaps
- openpi (pi0/pi0.5 open weights) and OpenVLA licence terms were not verified in this pass; I believe openpi is Apache 2.0 and OpenVLA MIT with a Llama-2-derived backbone caveat, but this is from memory and needs a primary check.
- Whether Pi API returns weights or is hosted-inference-only is not stated in coverage.
- No case law or insurance pricing on learned-policy failures found.
- Qualia's prices, funding and traction unknown.

---

## 9. Smallest credible first offering, and examples of tiny teams selling to robotics developers

### Takeaway
A generic "send us your model, we fine-tune it" job is the weakest possible first offer because it is now a free CLI flag or a waitlisted API from the model owner. The more defensible small offers use what the existing product already does — loading any robot in simulation and recording every run — as evaluation, diagnosis and sim data for a named robot, sold at low hundreds to low thousands of dollars to small teams that lack sim expertise. Evidence that anyone will pay for this is absent; it has to be tested with pre-sales.

### Cited Findings
- Price anchors in the market today: phospho PRO about EUR 35/month incl. cloud training (unconfirmed third-party figure) — [startup-seeker](https://startup-seeker.com/company/phospho~app) [B]; LoRA fine-tune compute $50-150 — [Robotics Center tutorial](https://www.roboticscenter.ai/learn/fine-tune-vla-model) [V]; managed 50-demo real-data pilot $2,500 and 500-episode project $8,000-15,000 — [Robotics Center](https://roboticscenter.ai/blog/robot-data-collection-cost) [V].
- Tiny-team examples selling to robotics developers: Vassar Robotics sold 120 SO-101-based kits at $219 (hardware, 2025) — [HN thread mirror](https://hn.svelte.dev/item/44240302) [B]; phospho (YC, small team) sells kits plus subscription — [YC](https://www.ycombinator.com/companies/phospho) [P]; Feather Robotics sells a roughly $30,000 developer robot and reports over $1M revenue (period unspecified; VC-backed, $7.6M pre-seed) — [TechCrunch, 24 Sep 2026](https://techcrunch.com/2026/09/24/meet-feather-the-startup-building-the-android-of-robotics-for-developers/) [N].
- Evaluation is under-served and hard: 50+ real rollouts per comparison, silent 0%-success failures after good-looking training — [Robotics Center](https://www.roboticscenter.ai/blog/scaling-vla-training-on-a-budget) [V]; [lerobot issue #2259](https://github.com/huggingface/lerobot/issues/2259) [B].
- Sim data as a supplement measurably helps when real demos are scarce (20% -> 55% with 250 sim trajectories added to 10 real, one task) — [arXiv 2606.10366](https://arxiv.org/html/2606.10366) [P] (verify ID).
- Feather's premise ("developers bring their own AI") and Wayve's CEO's view both imply a growing population of hardware makers who ship robots without a model and need per-embodiment post-training — [Runtime Wire](https://runtimewire.com/article/feather-robotics-developer-robot-platform) [N]; [TechCrunch](https://techcrunch.com/2026/08/26/robot-brain-builders-are-pushing-out-of-their-gpt-2-era/) [N].
- General developer-tool pricing advice: solo founders tend to under-price; the user is often not the budget holder; if everyone says yes immediately, the price is too low — [saas.group podcast](https://saas.group/podcasts/pricing-for-developers-mistake-most-solo-founders-make-david-boyne-eventcatalog/) [B].

### Inferences (candidate first offers, ordered by my judgement of credibility for a solo founder)
1. **Sim evaluation report for a specific open arm (SO-101, then one paid arm such as a Trossen/AgileX/UR model).** Customer supplies a LeRobot-format checkpoint; vendor returns N recorded sim rollouts across perturbations with success rates and failure clips, explicitly labelled simulation-verified. Plausible price: free tier for hobbyists, about $200-1,000 per report for labs/startups (my estimate; no comparable priced product found). Fits the product; avoids weight-custody issues if run locally in the app; does not compete with HF Jobs or Pi API. Risk: sim scores may not predict real performance, and customers know it.
2. **Embodiment onboarding pack for small arm makers.** A validated MJCF, task suite, sim dataset in LeRobot format and a baseline ACT/SmolVLA checkpoint for their arm, so their customers have a starting point. Sold to the OEM, one-off, low thousands of dollars (estimate, anchored below the $8k-15k real-data project price). This is the "model that works on our hardware" need for makers too small for a Scale partnership. Risk: needs outbound sales to OEMs, and requires real-robot validation that the vendor cannot perform alone.
3. **Synthetic dataset packs for co-training.** Sim trajectories for common tasks on SO-101/Koch/ALOHA-class arms to mix with a user's 10-50 real demos. Evidence of benefit exists in papers; price would have to be low (tens to low hundreds of dollars) and there is free data on the Hugging Face Hub. Weak business alone; useful as a funnel.
4. **Fixed-price fine-tune (SmolVLA/ACT/pi0) for SO-101 users.** Lowest credibility as a paid product: undercut by a free flag, a EUR 35 subscription and existing startups (Qualia, phospho). Only viable as a bundled convenience inside the other offers.
- Go/no-go reading: as framed ("robotics analogue of LLM fine-tuning services"), the evidence points to no-go — the LLM analogues did not endure, and the robotics incumbents bundled the function within about a year. A narrower evaluation/sim-data offer tied to specific embodiments is not ruled out by the evidence but is unproven; the cheapest test is to pre-sell option 1 or 2 to five to ten named small teams before building anything.
- A founder without real hardware should acquire at least one cheap physical arm (SO-101, $100-500) to publish sim-vs-real correlation for their own reports; without that number the "simulation-verified" claim has no stated predictive value.

### Gaps
- No example found of a solo founder or bootstrapped team earning meaningful revenue from software or services sold to robot-learning developers; the small-team successes found are hardware kits or VC-backed.
- No evidence of willingness to pay for third-party sim evaluation reports; no priced comparable.
- No data on how many small arm makers lack a sim model/baseline policy for their hardware.
- phospho's current pricing and revenue need a primary check.
