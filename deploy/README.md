# Cloud deployment

The whole system runs in one container, `deploy/Dockerfile`:

| Process | What it is |
|---|---|
| `uvicorn app.main:app` on **:7860** | API, single MuJoCo worker thread, and the static website (`NIMBOTICS_WEB_DIR`) |
| URSim 5.26 (UR5e) | Universal Robots' controller software, from UR's official `universalrobots/ursim_e-series` image |
| `ur_bridge` on :8765 (internal) | `ur_rtde` 1.6.5 bridge between the API and URSim |
| `ursim_setup.py` | Powers URSim on, releases the brakes, confirms the default safety configuration, and switches the pendant to Remote |

When the image is built, the following happen:

1. The pinned MuJoCo Menagerie models are fetched.
2. A demo registry is seeded from real simulation runs (`seed_demo.py`).
3. The website is exported as static files.

When the container starts, it copies the registry to a writable location. New runs last until the container
restarts.

## Google Cloud Run (free tier, replaces the server)

Simulations run in each person's engine now, so the hosted site is only the website and the Library: sign-in,
Stripe, the cloud feed and sharing (D104, D117). That needs no URSim, no robot models and no OpenGL. `deploy/library.Dockerfile`
builds just that (`NIMBOTICS_MODE=library`) for Cloud Run, which runs it only while visitors are there and stays
inside Google's monthly free tier at this site's traffic (about 2 million requests, 180,000 vCPU-seconds and 360,000
GiB-seconds a month at the time of writing; check Google's pricing page). Postgres (Neon) and R2 stay as they are.
The one thing outside the free tier is image storage: Artifact Registry keeps 0.5 GB free and the script keeps the
two newest images (about 480 MB each, one for a rollback), roughly 5 cents a month. The server idles at about 160 MB
of memory and starts in a few seconds.

What changes for visitors: the first page after a quiet spell waits a few seconds while Cloud Run starts the server.
Stripe retries webhooks, so a cold start never loses a payment. A shared run bundle can be at most 32 MB, which is also
Cloud Run's request limit, so a bundle right at that size may be refused by Google rather than with the Library's own
message.

What the image refuses (`deploy/library_start.sh`): starting without Postgres, R2, the session secret, the public
address or `NIMBOTICS_ORIGIN_SECRET`. Its disk is gone after every stop, so a Library on SQLite would lose every
account and subscription. A shared run's files are in R2 before the share is answered (D119).

1. **A Google Cloud project** with billing turned on (Google asks for a card even for the free tier). In **Billing →
   Budgets & alerts**, add a $1 budget so any charge emails you. Then sign in: `gcloud auth login`.
2. **Deploy.** Pick a region next to the Neon database (Neon's dashboard names it; for AWS us-east-1/us-east-2 use
   `us-east4` or `us-east1`). With the old server still running, so its settings can be copied:

   ```bash
   deploy/cloudrun.sh first <project-id> <region> root@<server-ip>
   ```

   It builds the image from the last commit, checks that it refuses to start without settings, pushes it to Artifact
   Registry, and deploys the `nimbotics` service with the server's settings plus a new `NIMBOTICS_ORIGIN_SECRET`. The
   live site is untouched: nimbotics.net still points at the server. Note the service address it prints
   (`https://nimbotics-<…>.run.app`); opening it shows "This address is not the Nimbotics site", which is correct.
3. **The www redirect** (Cloudflare dashboard, nimbotics.net zone): **Rules → Redirect Rules**, from the "Redirect
   from WWW to root" template, `https://www.nimbotics.net/*` → `https://nimbotics.net/${1}`, 308, query string kept.
   Redirect Rules run before Workers, so www never reaches the server.
4. **Point nimbotics.net at Cloud Run with the Worker** (`deploy/cloudflare-worker`, D120). Cloudflare's free plan
   cannot rewrite the Host header, which Cloud Run routes by, so an Origin Rule or a plain CNAME does not work. The
   Worker forwards each request to the run.app address and adds the origin secret and the visitor's address. From
   that folder, after `wrangler login` (it opens Cloudflare in the browser once):

   ```bash
   gcloud run services describe nimbotics --project <project-id> --region <region> --format=json \
     | python3 -c 'import json,sys; e=json.load(sys.stdin)["spec"]["template"]["spec"]["containers"][0]["env"]; sys.stdout.write(next(x["value"] for x in e if x["name"]=="NIMBOTICS_ORIGIN_SECRET"))' \
     | wrangler secret put ORIGIN_SECRET
   ```

   ```bash
   wrangler deploy
   ```

   Set `ORIGIN_URL` in `wrangler.toml` to the service address first. The route `nimbotics.net/*` takes over at once,
   in front of whatever the DNS record points at, so there is no gap. Without the Worker, nimbotics.net has no site:
   the old server behind the tunnel records was deleted on 2026-11-18. The free plan allows 100,000 Worker requests a day (every file a page loads counts).
5. **Check**, then retire the server:

   ```bash
   curl -s https://nimbotics.net/api/health
   ```

   It should print `"mode":"library"`. Then check that the run.app address prints the refusal, and that signing in,
   the /engine page's Nimbotics Cloud card and an engine's Library pull all work. Stop the old server's containers
   with `ssh root@<server-ip> 'docker rm -f nimbotics nimbotics-tunnel'` (`vps.sh start` there brings them back) and
   delete it in the Hetzner console once the site has run well for a few days. The tunnel DNS records can stay: the
   Worker answers before them. (Done 2026-11-18: the Hetzner server and its IPs are deleted.)

Later deploys build the last commit and keep the service's settings:

```bash
deploy/cloudrun.sh update <project-id> <region>
```

To change a setting: `gcloud run services update nimbotics --region <region> --update-env-vars KEY=value`. Settings
are plain environment variables on the service, visible to anyone with access to the Google Cloud project.

## Always-on server (the previous host)

The codespace's free hours cover about 30 hours a month. Running it past that costs about $0.36 an hour (~$260 a
month always on). A small server runs the same image all the time for a fraction of that (D103). It needs:

- an **x86_64 (amd64)** machine (URSim has no ARM build) with at least **2 vCPU, 4 GB RAM and 40 GB of disk**. The
  site idles at ~1.5 GB; `vps.sh setup` adds 4 GB of swap for the build and render peaks, and `vps.sh build` clears
  the ~10 GB build cache afterwards. The current host is a Hetzner CX23 (2 vCPU, 4 GB, $7.09 a month with IPv4): runs
  and video renders take longer than on the codespace's 4 cores. Hetzner can resize it to a larger type later.
- **Ubuntu 24.04**, with your ssh key added for `root` when you create it.

The site keeps its address: the same Cloudflare Tunnel token carries nimbotics.net to whichever machine runs it. The
Library is in Postgres and R2, so nothing else has to move. On the server the site listens on `127.0.0.1:7860` only and
the firewall opens ssh alone; visitors arrive through the tunnel's outbound connection.

From your computer, with the codespace still running (it holds the settings that get copied):

```bash
deploy/move_to_vps.sh prepare root@<server-ip>
```

This copies the committed code to `/opt/nimbotics`, installs Docker and the firewall (`deploy/vps.sh setup`), copies
the live site's settings and tunnel token from the codespace's containers into the server's root-only
`/etc/nimbotics/env` (never printed or stored on your computer), and builds the image (~15 minutes). The live site is
untouched. Then switch over:

```bash
deploy/move_to_vps.sh cutover root@<server-ip>
```

It starts the site and tunnel on the server, waits for `/api/health`, stops the codespace, and checks the public
address. For a moment both machines answer nimbotics.net; they share Postgres and R2, so visitors see one site. The
codespace is stopped, not deleted: `gh codespace start` brings it back if something is wrong. Once the server has run
well for a while, delete the codespace so its storage stops counting.

Later deploys (copy the committed code, rebuild, recreate the containers):

```bash
deploy/move_to_vps.sh update root@<server-ip>
```

To change a setting (e.g. a new `MODEL_API_KEY`), edit `/etc/nimbotics/env` on the server, then run
`bash /opt/nimbotics/deploy/vps.sh restart` there. Containers restart on their own after a reboot.

## GitHub Codespaces (free tier, the previous host)

`.devcontainer/devcontainer.json` asks for a 4-core, 16 GB machine with Docker. When the codespace is created,
`deploy/codespace.sh build` builds the same image (about 15 minutes). Each time the codespace starts,
`deploy/codespace.sh start` runs that image on port 7860.

```bash
gh codespace create -R adamzeineldin/nimbotics -b feat/ursim-execution -m standardLinux32gb --idle-timeout 240m
```

The repo was named `agentnet` until 2026-11-12 (D116). A codespace made before then, such as
`agentnet-demo`, keeps its checkout at `/workspaces/agentnet`; use that path in the commands below for it.

```bash
gh codespace ports visibility 7860:public -c <codespace-name>
```

The public link is `https://<codespace-name>-7860.app.github.dev`. Limits of the free tier:

- About 30 hours a month on this machine (120 core-hours).
- The codespace stops after 4 hours without activity in it; visitors to the link don't count as activity.
  Restart it with this command (or from github.com/codespaces) before a demo:

  ```bash
  gh codespace start -c <codespace-name>
  ```

- Runs and the registry are kept across stops, because the container is reused.
- The first time a browser opens the link, GitHub shows a one-time notice ("You are about to access a development
  port"); visitors click **Continue**.

### Turning on sign-in (Google and GitHub)

Without sign-in settings the public copy lets anyone start runs. To require an account for starting runs,
publishing skills and adding robots (browsing stays open), create the OAuth apps yourself and store their ids and
secrets as Codespaces secrets. Nimbotics never sees your passwords; it keeps only the name and avatar a provider
returns.

1. **GitHub**: github.com → Settings → Developer settings → OAuth Apps → New OAuth App.
   Homepage: `https://<codespace-name>-7860.app.github.dev`.
   Callback URL: `https://<codespace-name>-7860.app.github.dev/api/auth/callback/github`.
2. **Google**: Google Cloud console → APIs & Services → Credentials → Create OAuth client ID → Web application.
   Authorized redirect URI: `https://<codespace-name>-7860.app.github.dev/api/auth/callback/google`.
   The consent screen needs only the default `openid`, `email` and `profile` scopes.
3. Store each value as a Codespaces secret for this repository (each command prompts for the value):

   ```bash
   gh secret set GITHUB_CLIENT_ID --user --app codespaces --repos adamzeineldin/nimbotics
   ```

   Repeat for `GITHUB_CLIENT_SECRET`, `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`.
4. Restart the codespace so it sees the secrets, then recreate the container (runs are kept on the
   `nimbotics-runtime` volume):

   ```bash
   gh codespace ssh -c <codespace-name> -- 'bash -lc "docker rm -f nimbotics; cd /workspaces/nimbotics && bash deploy/codespace.sh start"'
   ```

`deploy/codespace.sh` passes the secrets into the container, sets `NIMBOTICS_PUBLIC_URL` to the codespace link
(OAuth redirects need the public address) and generates a session-signing secret.

On nimbotics.net, register `https://nimbotics.net/api/auth/callback/google` as the redirect URI instead (and set
`NIMBOTICS_PUBLIC_URL=https://nimbotics.net`, step 4 of "Own domain" below).

**Signing in on your own computer.** Add a second redirect URI to the same Google client:
`http://localhost:8000/api/auth/callback/google` (Google allows plain `http` for `localhost`). Then put the client id
and secret in the repo's `.env` next to `NIMBOTICS_SESSION_SECRET` and `NIMBOTICS_APP_URL=http://localhost:3000`
(the pages run on :3000 while the API runs on :8000), restart the backend, and open the app at
`http://localhost:3000` (not 127.0.0.1: the sign-in cookie is only sent to an API on the same site). With sign-in on,
the Lab asks for an account locally too.

### Turning on Meta Muse Spark

Without a model key the public copy uses the offline skill scout and route ranking, and says so on screen. To let
Muse plan on the live site, store your Meta Model API key as a Codespaces secret (the command prompts for it; the
key never enters the repository or the page):

```bash
gh secret set MODEL_API_KEY --user --app codespaces --repos adamzeineldin/nimbotics
```

Then restart the codespace and recreate the container as in step 4 above. The image uses the
`muse-spark-1.3-contributor` model and caps the skill scout at 200 model calls per day
(`NIMBOTICS_SCOUT_DAILY_MODEL_CALLS`); repeated questions are answered from a cache.

### Cloud Library (Neon Postgres + Cloudflare R2)

By default the Library (runs, skills, robots, users, posts) is one SQLite file plus run videos and uploaded robot
models on the `nimbotics-runtime` volume, so it lasts only as long as the codespace. With these settings the
records live in Postgres and the files in an R2 bucket; the volume is then only a cache (DECISIONS.md D95).
The bucket also holds every catalog arm's model under its pinned Menagerie commit, so a server without the
models fetches them (hash-checked) instead of failing (D97).

1. **Postgres**: create a free project at neon.tech and copy its connection string
   (`postgresql://…/neondb?sslmode=require`).
2. **R2**: in the Cloudflare dashboard, open **R2 → Create bucket** (name it `nimbotics`). Under
   **R2 → Manage API tokens**, create a token with **Object Read & Write** on that bucket and copy the access key id,
   the secret and the S3 endpoint (`https://<account id>.r2.cloudflarestorage.com`). Keep the bucket private (no
   public domain): files then leave it only through short-lived signed links, which is what keeps private runs and
   robots private. A public domain (`NIMBOTICS_S3_PUBLIC_URL`) would serve every file to anyone who knows its address.
3. Store them as Codespaces secrets (each command prompts for the value):

   ```bash
   gh secret set DATABASE_URL --user --app codespaces --repos adamzeineldin/nimbotics
   ```

   Repeat for `NIMBOTICS_S3_ENDPOINT`, `NIMBOTICS_S3_BUCKET`, `NIMBOTICS_S3_ACCESS_KEY_ID`,
   and `NIMBOTICS_S3_SECRET_ACCESS_KEY`.
4. Restart the codespace so it picks up the secrets, pull this branch there and rebuild the image (it now includes
   the Postgres and S3 libraries):

   ```bash
   gh codespace ssh -c <codespace-name> -- 'bash -lc "cd /workspaces/nimbotics && git pull && bash deploy/codespace.sh build"'
   ```

5. While the old site keeps running, copy its Library from the volume into Postgres and R2 with the new image. The
   check first proves the R2 keys can write, list, read and delete; the copy keeps every id, skips rows already
   there, uploads the catalog arm models with their hashes, and can be re-run:

   ```bash
   gh codespace ssh -c <codespace-name> -- 'bash -lc "docker run --rm -v nimbotics-runtime:/app/runtime -e DATABASE_URL -e NIMBOTICS_S3_ENDPOINT -e NIMBOTICS_S3_BUCKET -e NIMBOTICS_S3_ACCESS_KEY_ID -e NIMBOTICS_S3_SECRET_ACCESS_KEY nimbotics-cloud bash -lc \"cd /app/backend && /app/venv/bin/python scripts/make_bucket.py --check && /app/venv/bin/python scripts/copy_to_cloud.py\""'
   ```

6. Recreate the site container so it starts on Postgres and R2 (as in step 4 of "Turning on sign-in").

To try the same setup on your own computer, `deploy/cloud-dev.compose.yml` runs Postgres and an S3 stand-in in
Docker. Its header lists the `.env` lines to use.

### Own domain (nimbotics.net)

A codespace link can't take a custom domain, because GitHub's proxy only answers for its own hostname. A free
Cloudflare Tunnel connects the domain to the site instead. The tunnel only makes outbound connections from the
codespace, Cloudflare provides HTTPS, and visitors no longer see GitHub's "development port" notice.

1. Buy the domain. Then, in the Cloudflare dashboard, choose **Add a domain** (Free plan) and change the
   registrar's nameservers to the two that Cloudflare shows. If you buy the domain from Cloudflare Registrar, it is
   already set up this way.
2. Go to **Zero Trust → Networks → Tunnels → Create a tunnel → Cloudflared**, name it `nimbotics`, and copy the
   token from the install command (the long string after `--token`).
3. In the tunnel, open **Public hostnames** and add two:
   - `nimbotics.net` → service `HTTP`, URL `localhost:7860`
   - `www.nimbotics.net` → the same service (the site redirects www to `https://nimbotics.net`)
4. Store the tunnel token and the public address as Codespaces secrets:

   ```bash
   gh secret set CLOUDFLARE_TUNNEL_TOKEN --user --app codespaces --repos adamzeineldin/nimbotics
   ```

   ```bash
   gh secret set NIMBOTICS_PUBLIC_URL --user --app codespaces --repos adamzeineldin/nimbotics --body https://nimbotics.net
   ```

5. If sign-in is turned on, change the OAuth apps to the new address: homepage `https://nimbotics.net`,
   callbacks `https://nimbotics.net/api/auth/callback/github` and `https://nimbotics.net/api/auth/callback/google`.
6. Restart the codespace so it picks up the secrets. Then recreate the site container so it gets the new public
   URL. Runs are kept on the volume. `codespace.sh start` also starts the `nimbotics-tunnel` container:

   ```bash
   gh codespace ssh -c <codespace-name> -- 'bash -lc "docker rm -f nimbotics; cd /workspaces/nimbotics && bash deploy/codespace.sh start"'
   ```

7. Check the result: `curl -sI https://nimbotics.net/api/health` should return 200, and
   `curl -sI https://www.nimbotics.net/` should return a 308 redirect to `https://nimbotics.net/`. To see the
   tunnel's logs, run `docker logs nimbotics-tunnel` in the codespace.

The domain is only as available as the codespace. While the codespace is stopped (after 4 hours without activity,
or when the monthly free hours run out), nimbotics.net shows a Cloudflare error page. "Always-on server" above moves
the site, tunnel token included, to a server that stays up. The domain setup stays the same.

## Hugging Face Spaces (needs PRO)

Since 2026, Docker Spaces on free CPU need a PRO subscription ($9/month); creating one without it returns HTTP 402.

Log in once yourself:

```bash
hf auth login
```

Use a token with write access from https://huggingface.co/settings/tokens. Then push:

```bash
deploy/push_space.sh <your-user>/nimbotics
```

The script uploads the committed files only, so `.env` and local data are never uploaded. It puts the Dockerfile
at the Space root and adds the Space front matter to `README.md`. The first build takes about 15–25 minutes.

Defaults on the public copy:

- No `MODEL_API_KEY`, so strategy reasoning is the offline planner. If you add the key as a Space secret, every
  visitor could spend your Meta credits.
- At most 3 queued simulation jobs (`NIMBOTICS_MAX_PENDING_JOBS`). Further requests get HTTP 429.
- URSim is ready about 1–2 minutes after start. Until then, the "also run on URSim" option stays disabled, and
  How it works shows the reason.
- A free Space sleeps after 48 h without visitors, and its disk is not persistent.

## Run the same image locally

```bash
docker build -f deploy/Dockerfile -t nimbotics-cloud .
```

```bash
docker run --rm -p 7860:7860 nimbotics-cloud
```

Then open http://localhost:7860. On Apple Silicon the image runs under amd64 emulation, so it is slow but works.

## Before the site shows the one-line engine installer

A site built from this tree shows the engine's source steps on /engine and in the Lab, not the one-line installer,
because the installer's release does not exist yet and its address answers 404 (DECISIONS.md D113). Only once a
release is published (after 2026-11-10, never before):

1. Check that the release address answers. This must print `200`:
   `curl -sIL -o /dev/null -w '%{http_code}\n' https://github.com/adamzeineldin/nimbotics/releases/latest/download/install.sh`
2. Then, and only then, add `NEXT_PUBLIC_ENGINE_INSTALLER=published` to the `next build` line in `deploy/Dockerfile`.

## Turning on Nimbotics Cloud billing (D117)

Billing is off until `NIMBOTICS_BILLING=stripe` is set; with it off, pulling and sharing stay free. Start with
Stripe **test mode** keys (`sk_test_…`): the /engine page then shows "Stripe test mode: no real charges".

1. In Stripe, make a Product ("Nimbotics Cloud") with one recurring monthly Price; copy its `price_…` id. The page
   shows whatever amount that Price has.
2. Turn on the Customer Portal (Settings → Billing → Customer portal) so Manage billing can open.
3. Add a webhook endpoint `https://<site>/api/billing/webhook` for `checkout.session.completed` and
   `customer.subscription.created`, `.updated`, `.deleted`, `.paused`, `.resumed`; copy its `whsec_…` secret.
4. Put these in the server's `/etc/nimbotics/env` (never in git) and restart the site:

   ```
   NIMBOTICS_BILLING=stripe
   STRIPE_SECRET_KEY=sk_test_…
   STRIPE_WEBHOOK_SECRET=whsec_…
   STRIPE_PRICE_ID=price_…
   ```

   The site also needs `NIMBOTICS_PUBLIC_URL` (the server already has it), which Stripe sends people back to.
   A missing one stops the server at start with its name. A restricted key (`rk_…`) needs write access to
   Customers, Checkout Sessions and Customer portal, and read access to Subscriptions and Prices.

To try it on a laptop, `stripe listen --forward-to localhost:8000/api/billing/webhook` prints a `whsec_…` for the
local server. Pay with Stripe's test card 4242 4242 4242 4242, then the card on /engine should turn Active within a
few seconds. Switch to live keys only after that works end to end.

## What this is not

URSim is controller software on an idealized arm. The obstacle exists only in MuJoCo, and no physical robot is
attached. The site labels every result with its source: a real recording, a MuJoCo simulation, URSim controller
software, or model-written text.
