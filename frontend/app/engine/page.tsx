import Link from "next/link";
import { Suspense, type ReactNode } from "react";
import { CloudPlan } from "@/components/CloudPlan";
import { ConnectedComputers } from "@/components/ConnectedComputers";
import { Command, InstallSteps, SafariNotice, SourceSteps } from "@/components/lab/EngineNeeded";
import { Disclosure } from "@/components/ui";
import {
  ENGINE_GUIDE, ENGINE_HOME, ENGINE_PORT, FREE_SPACE_GB, INSTALL_COMMAND, INSTALL_SCRIPT_URL, LINUX_GL_PACKAGES, MIN_GLIBC,
  MIN_MACOS, UNINSTALL_ALL_COMMAND, UNINSTALL_COMMAND, installSizes,
} from "@/lib/engineInstall";
import {
  ALL_MODELS_BYTES, DEFAULT_MODELS_BYTES, MENAGERIE_MODELS, MENAGERIE_URL, licenceUrl, megabytes,
} from "@/lib/menagerieCredit";

export const metadata = { title: "The engine · Nimbotics" };

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-2">
      <h2 className="text-lg font-medium">{title}</h2>
      <div className="space-y-2 text-[15px] leading-relaxed text-ink-2">{children}</div>
    </section>
  );
}

const Path = ({ children }: { children: ReactNode }) => <span className="font-mono text-sm">{children}</span>;

function Sizes() {
  const { parts, totalMb } = installSizes(DEFAULT_MODELS_BYTES);
  return (
    <>
      <p>About {totalMb} MB on disk by the first start:</p>
      <ul className="list-disc space-y-1 pl-5">
        <li>uv, the tool that installs it: {parts.uv} MB.</li>
        <li>Its own copy of Python 3.13: {parts.python} MB. It does not use or change any Python you already have.</li>
        <li>The engine, MuJoCo and the other packages it needs: {parts.engine} MB.</li>
        <li>The two robots the Lab starts with, Panda and UR5e: {parts.models} MB. Each other robot
          downloads when you add it; all ten take {megabytes(ALL_MODELS_BYTES)} MB.</li>
      </ul>
    </>
  );
}

function SupportList() {
  return (
    <>
      <ul className="list-disc space-y-1 pl-5">
        <li><strong className="font-medium text-ink">Macs with Apple silicon</strong> (M1 or newer), macOS {MIN_MACOS} or newer.</li>
        <li><strong className="font-medium text-ink">64-bit Linux</strong> (Intel/AMD or ARM) with glibc {MIN_GLIBC} or newer,
          such as Debian, Ubuntu and Fedora. Limited for now: an install and a simulation have passed only in containers
          (Debian 12 on Intel/AMD and ARM; Ubuntu 24.04, Ubuntu 26.04 and Fedora 41 on ARM), never yet on a Linux
          desktop. If the computer has no OpenGL libraries, the engine stops and names the package to install, for
          example <Path>{LINUX_GL_PACKAGES.debian}</Path> or <Path>{LINUX_GL_PACKAGES.fedora}</Path> (that message
          was checked on each of those).</li>
      </ul>
      <p>The installer stops before downloading anything on:</p>
      <ul className="list-disc space-y-1 pl-5">
        <li>Intel Macs: MuJoCo 3.17, the simulator, has no build for them. On an Apple silicon Mac, use Terminal
          itself, not one running under Rosetta.</li>
        <li>Linux without glibc, such as Alpine: MuJoCo has no build for it.</li>
        <li>Windows on ARM.</li>
      </ul>
      <p>Windows is not supported yet: the engine has not been tested there.</p>
    </>
  );
}

/** Update and remove, for the installed engine or a source copy (lib/engineInstall.ts, ENGINE_GUIDE). */
function UpdateAndRemove() {
  if (!ENGINE_GUIDE.installer) {
    return (
      <>
        <p>To update a copy run from the source code, stop the engine and run:</p>
        <Command command={ENGINE_GUIDE.update} label="Update command" />
        <p>
          To remove it, delete the <Path>nimbotics</Path> folder. Its runs, videos, robots, log and settings are
          in <Path>{ENGINE_HOME}</Path>; delete that folder too if you no longer want them.
        </p>
      </>
    );
  }
  return (
    <>
      <p>To update, stop the engine and run the install line again. Your runs, robots and connection are kept.</p>
      <Command command={INSTALL_COMMAND} label="Install command" />
      <p>
        To remove it, stop it and run the line below. It removes the engine, its Python and uv, the start command
        and the downloaded robot models, and deletes this computer&apos;s Library token. Your runs, videos, robots,
        log and settings stay in <Path>{ENGINE_HOME}</Path>.
      </p>
      <Command command={UNINSTALL_COMMAND} label="Uninstall command" />
      <p>To delete those as well, use this line instead:</p>
      <Command command={UNINSTALL_ALL_COMMAND} label="Uninstall everything command" />
    </>
  );
}

function ModelCredits() {
  return (
    <>
      <p>
        The robot models come from <a href={MENAGERIE_URL} className="text-accent hover:underline">MuJoCo Menagerie</a> by
        Google DeepMind. Your engine downloads them from GitHub, unchanged, at one fixed version and checks every file;
        Nimbotics does not hand them out itself. Each model keeps its own licence:
      </p>
      <ul className="grid gap-x-6 gap-y-1 pl-5 sm:grid-cols-2">
        {MENAGERIE_MODELS.map((m) => (
          <li key={m.dir} className="list-disc">
            {m.name}: <a href={licenceUrl(m.dir)} className="text-accent hover:underline">{m.licence}</a>
          </li>
        ))}
      </ul>
    </>
  );
}

/** What the local engine is and how to install it (DECISIONS.md D104, D105, D110). Every claim matches app/engine_cli.py. */
export default function Page() {
  return (
    <article className="mx-auto max-w-2xl space-y-8">
      <header className="space-y-2">
        <p className="eyebrow">Nimbotics engine</p>
        <h1 className="text-[34px] font-light tracking-[-0.025em]">Run the Lab on your computer</h1>
        <p className="text-[15px] leading-relaxed text-ink-2">
          The Library lives on this site: every robot, skill and run anyone has shared. The Lab&apos;s work, simulating
          each motion in MuJoCo before it is trusted, runs in the engine on your own computer. Start it, open
          the <Link href="/lab" className="text-accent hover:underline">Lab</Link>, and the Lab finds it by itself.
        </p>
      </header>
      <Section title="Install it on a Mac or Linux">
        <SafariNotice />
        <InstallSteps />
        {ENGINE_GUIDE.installer && (
          <p>
            It needs no administrator password: everything goes in a <Path>{ENGINE_HOME}</Path> folder in your home
            folder, and your shell settings are not changed. You can <a href={INSTALL_SCRIPT_URL} className="text-accent hover:underline">read the installer</a> first.
          </p>
        )}
      </Section>
      {ENGINE_GUIDE.installer && (
        <Section title="What it downloads">
          <p>Measured on an Apple silicon Mac; on Linux the packages are larger. Have about {FREE_SPACE_GB} GB free while it installs.</p>
          <Sizes />
          <p>Every download is checked against a fixed fingerprint (a SHA-256 hash) before it is used.</p>
        </Section>
      )}
      <Section title="Which computers it runs on">
        <SupportList />
      </Section>
      <Section title="Starting and stopping">
        <p>Nothing starts by itself. Each time you want the Lab, open a terminal and run:</p>
        <Command command={ENGINE_GUIDE.start} label="Start command" />
        <p>
          It runs while that terminal is open. Press Ctrl+C, close the terminal or restart the computer, and it stops.
          A run that was still going then shows as failed: &ldquo;The engine stopped before this run finished&rdquo;.
          Starting it a second time just says it is already running.
        </p>
      </Section>
      <Section title="Updating and removing it">
        <UpdateAndRemove />
        <p>
          Deleting the token on this computer does not disconnect it from your account. If it was connected, press
          Disconnect next to it under Connected computers below.
        </p>
      </Section>
      <Section title="What it does and does not do">
        <ul className="list-disc space-y-1 pl-5">
          <li>It listens only on your own computer (127.0.0.1, port {ENGINE_PORT}). Other machines cannot reach it.</li>
          <li>Robots you add or upload while it runs go to the engine, not to the Library.</li>
          <li>It keeps its runs, videos, robots and log in <Path>{ENGINE_HOME}</Path>, and never writes to this
            site&apos;s database. The log is <Path>{ENGINE_HOME}/logs/engine.log</Path>.</li>
          <li>It needs no account. Pages from this site may call it; other websites may not.</li>
          <li>Planning uses the offline planner unless you give the engine your own model key: a line
            <Path> MODEL_API_KEY=…</Path> in <Path>{ENGINE_HOME}/.env</Path>.</li>
          <li>Opening the Lab copies public skills from the Library. It does not copy other people&apos;s uploaded robots.
            Where the Library charges for its cloud, copying and sharing need a connected account with a Nimbotics Cloud
            subscription (below); everything else works without one.</li>
          <li>Nothing leaves your computer until you press Share to the Library, and then it stays private until you make it public.</li>
          <li>Once public, a shared skill is re-run by Nimbotics. Until then it says it was simulation-verified on your computer. If the re-run does not match what it claims, it leaves the public Library and you are told why.</li>
        </ul>
      </Section>
      <Section title="Nimbotics Cloud">
        <Suspense fallback={null}><CloudPlan /></Suspense>
      </Section>
      <Section title="Connected computers">
        <ConnectedComputers />
      </Section>
      <Section title="If the Lab cannot find it">
        <ul className="list-disc space-y-1 pl-5">
          <li>Check that the engine is still running in its terminal, and that it printed its ready line.</li>
          <li>Safari may not let this site reach the engine. Use Chrome or Firefox for the Lab.</li>
          <li>Your browser may ask whether this site may reach apps on your computer or your local network. Click
            Allow: that is how the page talks to the engine. If you refused, allow it again in the site&apos;s settings,
            from the icon at the left of the address bar.</li>
          <li>Another program on port {ENGINE_PORT} stops the engine starting; the engine names it when it can.</li>
          <li>An engine older than this site asks to be updated: {ENGINE_GUIDE.installer ? "run the install line again" : "run the update command above"}.</li>
          <li>Some browser extensions block sites from reaching your computer. Try without them.</li>
        </ul>
      </Section>
      <Section title="Robot models">
        <ModelCredits />
      </Section>
      {ENGINE_GUIDE.installer && (
        <Disclosure summary="Run it from the source code instead" hint="for people working on Nimbotics">
          <SourceSteps />
        </Disclosure>
      )}
    </article>
  );
}
