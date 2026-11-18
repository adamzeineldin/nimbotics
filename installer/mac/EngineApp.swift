// Nimbotics Engine.app: a menu-bar app that runs the bundled engine (DECISIONS.md D122).
//
// It starts `python -I -m app.engine_cli` from the app's own Resources, shows what the engine is doing in the menu
// bar, opens the Lab once the engine is ready, and stops the engine when the app quits. No Terminal window, no
// installer: everything the engine needs is inside the app, and its runs stay in ~/.nimbotics as with the CLI.
//
// The words it waits for are printed by backend/app/engine_cli.py (ready_message and the "already running" line);
// installer/tests/test_mac_app.py fails if they drift apart.

import AppKit

enum Engine {
    static let readyPrefix = "Nimbotics engine ready at"
    static let alreadyRunningPrefix = "A Nimbotics engine is already running at"
    static let labURL = URL(string: "https://nimbotics.net/lab")!
    static let home = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent(".nimbotics")
    static let logFile = home.appendingPathComponent("logs/engine.log")
    static let stopGraceSeconds = 6.0
    // After the engine exits, how long to wait for the rest of its output before acting on what it said.
    static let outputGraceSeconds = 1.0
    static let tailLines = 8
    // Safari blocks an https page from reaching http://127.0.0.1, so the Lab opens in one of these when it is there.
    static let labBrowsers = ["com.google.Chrome", "org.mozilla.firefox", "com.microsoft.edgemac", "com.brave.Browser",
                              "company.thebrowser.Browser", "org.chromium.Chromium"]
    static let safari = "com.apple.Safari"
}

/// Splits raw output into lines on byte 0x0A, so a UTF-8 character cut between two reads is never lost.
struct LineReader {
    private var buffer = Data()

    mutating func feed(_ data: Data) -> [String] {
        buffer.append(data)
        var lines: [String] = []
        while let newline = buffer.firstIndex(of: 0x0A) {
            lines.append(String(decoding: buffer[buffer.startIndex..<newline], as: UTF8.self))
            buffer = Data(buffer[buffer.index(after: newline)...])
        }
        return lines
    }

    /// Whatever is left once the output has ended, as a last line.
    mutating func finish() -> [String] {
        defer { buffer = Data() }
        return buffer.isEmpty ? [] : [String(decoding: buffer, as: UTF8.self)]
    }
}

/// One engine process and what this app knows about it.
@MainActor
final class EngineRun {
    let process: Process
    let keepAlive: Pipe // its stdin: closed when this app goes away, which stops the engine (engine_cli.watches_stdin)
    var reader = LineReader()
    var exitStatus: Int32?
    var outputEnded = false
    var finished = false
    var onFinished: [@MainActor () -> Void] = []

    init(process: Process, keepAlive: Pipe) {
        self.process = process
        self.keepAlive = keepAlive
    }
}

enum EngineState: Equatable {
    case starting(String)
    case ready
    case usingOther
    case failed(String)
    case stopped
}

@MainActor
final class AppDelegate: NSObject, NSApplicationDelegate, NSMenuDelegate {
    private var statusItem: NSStatusItem!
    private let statusLine = NSMenuItem(title: "Starting…", action: nil, keyEquivalent: "")
    private let restartItem = NSMenuItem(title: "Restart the Engine", action: #selector(restartEngine), keyEquivalent: "r")
    private var run: EngineRun?
    private var tail: [String] = []
    private var alerts: [(NSAlert, @MainActor (NSApplication.ModalResponse) -> Void)] = []
    private var showingAlert = false
    private var signalSources: [DispatchSourceSignal] = []
    private var labOpened = false
    private var quitting = false
    private var restarting = false
    private var state: EngineState = .starting("Starting…") { didSet { render() } }

    func applicationDidFinishLaunching(_ notification: Notification) {
        statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        statusItem.menu = buildMenu()
        render()
        quitOnSignals()
        startEngine()
    }

    /// `kill`, a logout or a restart sends SIGTERM: quit properly, so the engine is stopped too.
    private func quitOnSignals() {
        for number in [SIGTERM, SIGHUP] {
            signal(number, SIG_IGN)
            let source = DispatchSource.makeSignalSource(signal: number, queue: .main)
            // Not inside this dispatch block: quitting waits for replies that arrive on the main queue.
            source.setEventHandler { [weak self] in self?.onMainRunLoop { NSApp.terminate(nil) } }
            source.resume()
            signalSources.append(source)
        }
    }

    // Opening the app again (from Finder or the Dock) while it runs: take the visitor to the Lab.
    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        openLab()
        return false
    }

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        quitting = true
        guard let current = run, !current.finished else { return .terminateNow }
        stop(current) { NSApp.reply(toApplicationShouldTerminate: true) }
        return .terminateLater
    }

    // MARK: menu

    private func buildMenu() -> NSMenu {
        let menu = NSMenu()
        menu.autoenablesItems = false
        statusLine.isEnabled = false
        menu.addItem(statusLine)
        menu.addItem(.separator())
        menu.addItem(item("Open the Lab", #selector(openLabAction), "l"))
        menu.addItem(item("Show Runs and Files", #selector(showHome), ""))
        menu.addItem(item("Show the Log", #selector(showLog), ""))
        menu.addItem(.separator())
        restartItem.target = self
        menu.addItem(restartItem)
        menu.addItem(item("Quit Nimbotics Engine", #selector(quit), "q"))
        return menu
    }

    private func item(_ title: String, _ action: Selector, _ key: String) -> NSMenuItem {
        let made = NSMenuItem(title: title, action: action, keyEquivalent: key)
        made.target = self
        return made
    }

    private func render() {
        guard let button = statusItem?.button else { return }
        let (text, symbol): (String, String) = {
            switch state {
            case .starting(let what): return (what, "circle.dotted")
            case .ready: return ("Engine running on this Mac", "circle.fill")
            case .usingOther: return ("Using an engine that was already running", "circle.fill")
            case .failed: return ("The engine stopped: see the log", "exclamationmark.triangle")
            case .stopped: return ("The engine is stopped", "circle")
            }
        }()
        statusLine.title = text
        button.image = NSImage(systemSymbolName: symbol, accessibilityDescription: "Nimbotics Engine: \(text)")
        button.image?.isTemplate = true
        button.toolTip = "Nimbotics Engine: \(text)"
        restartItem.isEnabled = state != .usingOther
    }

    // MARK: engine process

    private func startEngine() {
        guard let resources = Bundle.main.resourceURL else { return fail("The app is damaged: it has no Resources folder.") }
        let python = resources.appendingPathComponent("python/bin/python3")
        guard FileManager.default.isExecutableFile(atPath: python.path) else {
            return fail("The app is damaged: its Python is missing. Download it again.")
        }
        let child = Process()
        child.executableURL = python
        // -I ignores PYTHON* variables, so the flags say it: -B never writes bytecode into the signed app, -u unbuffered.
        child.arguments = ["-I", "-B", "-u", "-m", "app.engine_cli"]
        var env = ProcessInfo.processInfo.environment
        env["NIMBOTICS_LAUNCHER"] = "mac-app"
        child.environment = env
        child.currentDirectoryURL = FileManager.default.homeDirectoryForCurrentUser
        let output = Pipe()
        let keepAlive = Pipe()
        child.standardOutput = output
        child.standardError = output
        child.standardInput = keepAlive
        let current = EngineRun(process: child, keepAlive: keepAlive)
        let which = ObjectIdentifier(current)
        output.fileHandleForReading.readabilityHandler = { [weak self] handle in
            let data = handle.availableData
            if data.isEmpty { handle.readabilityHandler = nil } // end of output
            DispatchQueue.main.async { self?.received(data, from: which) }
        }
        child.terminationHandler = { [weak self] done in
            let status = done.terminationStatus
            DispatchQueue.main.async { self?.exited(status, from: which) }
        }
        tail = []
        state = .starting("Starting the engine…")
        do {
            try child.run()
            run = current
        } catch {
            fail("The engine could not start: \(error.localizedDescription)")
        }
    }

    private func received(_ data: Data, from which: ObjectIdentifier) {
        guard let current = run, ObjectIdentifier(current) == which, !current.finished else { return }
        if data.isEmpty {
            current.outputEnded = true
            current.reader.finish().forEach(read)
            if current.exitStatus != nil { finish(current) }
            return
        }
        current.reader.feed(data).forEach(read)
    }

    private func exited(_ status: Int32, from which: ObjectIdentifier) {
        guard let current = run, ObjectIdentifier(current) == which, !current.finished else { return }
        current.exitStatus = status
        if current.outputEnded { return finish(current) }
        // A child of the engine may still hold the output open: do not wait for it forever.
        DispatchQueue.main.asyncAfter(deadline: .now() + Engine.outputGraceSeconds) { [weak self] in
            self?.finish(current)
        }
    }

    private func read(_ raw: String) {
        let line = raw.trimmingCharacters(in: .whitespaces)
        guard !line.isEmpty else { return }
        tail = Array((tail + [line]).suffix(Engine.tailLines))
        if line.hasPrefix(Engine.readyPrefix) {
            state = .ready
            openLabOnce()
        } else if line.hasPrefix(Engine.alreadyRunningPrefix) {
            state = .usingOther
            openLabOnce()
        } else if case .starting = state, line.hasPrefix("Downloading the ") {
            state = .starting("Downloading robot models (first start only)…")
        } else if case .starting = state, line.hasPrefix("OpenGL:") {
            state = .starting("Checking that this Mac can draw robots…")
        } else if case .starting = state, line.hasPrefix("Robot models ready") {
            state = .starting("Loading the engine…")
        }
    }

    /// The engine has exited and its output is read (or no longer waited for): act on it, exactly once.
    private func finish(_ current: EngineRun) {
        guard !current.finished, run === current else { return }
        current.finished = true
        current.reader.finish().forEach(read)
        let status = current.exitStatus ?? -1
        run = nil
        let waiting = current.onFinished
        current.onFinished = []
        waiting.forEach { $0() }
        if quitting { return }
        if restarting {
            restarting = false
            return startEngine()
        }
        if state == .usingOther { return } // it handed over to the engine already running and exited on purpose
        if status == 0 || status == 130 { // 130: stopped with Ctrl+C or a signal (engine_cli.EXIT_INTERRUPTED)
            state = .stopped
            return
        }
        fail(tail.isEmpty ? "The engine stopped (exit code \(status))." : tail.joined(separator: "\n"))
    }

    /// Ask the engine to stop (Ctrl+C), then force it after a few seconds. A run in progress shows as failed later.
    private func stop(_ current: EngineRun, then done: @escaping @MainActor () -> Void) {
        current.onFinished.append(done)
        let child = current.process
        if child.isRunning { child.interrupt() }
        DispatchQueue.main.asyncAfter(deadline: .now() + Engine.stopGraceSeconds) { [weak self] in
            if child.isRunning { kill(child.processIdentifier, SIGKILL) }
            // Its exit is normally seen by now; never leave a quit waiting on a signal that was missed.
            DispatchQueue.main.asyncAfter(deadline: .now() + Engine.outputGraceSeconds * 2) {
                if current.exitStatus == nil, !child.isRunning { current.exitStatus = child.terminationStatus }
                if current.exitStatus != nil { self?.finish(current) }
            }
        }
    }

    private func fail(_ details: String) {
        state = .failed(details)
        let alert = NSAlert()
        alert.alertStyle = .warning
        alert.messageText = "The Nimbotics engine stopped"
        alert.informativeText = details
        alert.addButton(withTitle: "Try Again")
        alert.addButton(withTitle: "Show the Log")
        alert.addButton(withTitle: "Quit")
        present(alert) { [weak self] answer in
            guard let self, !self.quitting, self.run == nil else { return }
            switch answer {
            case .alertFirstButtonReturn: self.startEngine()
            case .alertSecondButtonReturn: self.showLog()
            default: NSApp.terminate(nil)
            }
        }
    }

    /// One alert at a time, each shown after the current event is handled, so none ever opens inside another.
    private func present(_ alert: NSAlert, then handle: @escaping @MainActor (NSApplication.ModalResponse) -> Void = { _ in }) {
        alerts.append((alert, handle))
        onMainRunLoop { [weak self] in self?.showNextAlert() }
    }

    /// Runs `work` from the main run loop in its default mode, never from inside a main-queue block. A modal alert or
    /// a delayed quit there still lets main-queue work (the engine's output and exit) through, and nothing nests.
    private func onMainRunLoop(_ work: @escaping @MainActor () -> Void) {
        RunLoop.main.perform(inModes: [.default]) { MainActor.assumeIsolated { work() } }
    }

    private func showNextAlert() {
        guard !showingAlert, !alerts.isEmpty else { return }
        let (alert, handle) = alerts.removeFirst()
        showingAlert = true
        NSApp.activate(ignoringOtherApps: true)
        let answer = alert.runModal()
        showingAlert = false
        handle(answer)
        showNextAlert()
    }

    // MARK: actions

    @objc private func openLabAction() { openLab() }

    private func openLabOnce() {
        guard !labOpened else { return }
        labOpened = true
        openLab()
    }

    /// The Lab in the default browser, unless that is Safari, which cannot reach the engine from an https page.
    private func openLab() {
        let workspace = NSWorkspace.shared
        let defaultBrowser = workspace.urlForApplication(toOpen: Engine.labURL)
            .flatMap { Bundle(url: $0)?.bundleIdentifier }
        guard defaultBrowser == Engine.safari else {
            workspace.open(Engine.labURL)
            return
        }
        for id in Engine.labBrowsers {
            if let app = workspace.urlForApplication(withBundleIdentifier: id) {
                workspace.open([Engine.labURL], withApplicationAt: app, configuration: NSWorkspace.OpenConfiguration())
                return
            }
        }
        workspace.open(Engine.labURL)
        let alert = NSAlert()
        alert.messageText = "Use Chrome or Firefox for the Lab"
        alert.informativeText = "Safari does not let the website reach the engine on your Mac. The engine is running; " +
            "open \(Engine.labURL.absoluteString) in Chrome, Firefox or Edge."
        present(alert)
    }

    @objc private func showHome() {
        try? FileManager.default.createDirectory(at: Engine.home, withIntermediateDirectories: true)
        NSWorkspace.shared.open(Engine.home)
    }

    @objc private func showLog() {
        if FileManager.default.fileExists(atPath: Engine.logFile.path) {
            NSWorkspace.shared.open(Engine.logFile)
        } else {
            showHome()
        }
    }

    @objc private func restartEngine() {
        guard let current = run, !current.finished else { return startEngine() }
        restarting = true
        state = .starting("Restarting…")
        stop(current) {}
    }

    @objc private func quit() { NSApp.terminate(nil) }
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.setActivationPolicy(.accessory)
app.run()
