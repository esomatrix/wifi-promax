// Wifi ProMax for Mac. Starts the measuring service that ships inside the app, shows its page
// in a window, and stops the service when the app quits. Built by mac/build.sh.
import Cocoa
import CoreLocation
import WebKit

final class App: NSObject, NSApplicationDelegate, WKNavigationDelegate, CLLocationManagerDelegate {
    private let dark = NSColor(srgbRed: 0.078, green: 0.098, blue: 0.114, alpha: 1)     // the page's own background
    private var window: NSWindow!
    private var page: WKWebView!
    private var service: Process?
    private var address: URL?           // where the service answers, once it has said so
    private var said = ""               // everything the service printed, for the error message
    private var quitting = false
    private let location = CLLocationManager()
    private var askedForLocation = false

    func applicationDidFinishLaunching(_ note: Notification) {
        NSApp.mainMenu = menu()
        showWindow()
        startService()
        askForWifiNames()
        NSApp.activate(ignoringOtherApps: true)
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ app: NSApplication) -> Bool { true }

    func applicationWillTerminate(_ note: Notification) { stopService() }

    // MARK: the measuring service

    private func startService() {
        let inside = Bundle.main.resourceURL!
        #if arch(arm64)
        let python = inside.appendingPathComponent("python-arm64/bin/python3")
        #else
        let python = inside.appendingPathComponent("python-x86_64/bin/python3")
        #endif
        let service = Process()
        service.executableURL = python
        // -I: use nothing from outside the app. -B: write nothing into the app.
        service.arguments = ["-I", "-B", inside.appendingPathComponent("dashboard/server.py").path, "--app"]
        let pipe = Pipe()
        service.standardOutput = pipe
        service.standardError = pipe
        pipe.fileHandleForReading.readabilityHandler = { [weak self] handle in
            let data = handle.availableData
            if data.isEmpty { handle.readabilityHandler = nil; return }       // the service closed its end
            DispatchQueue.main.async { self?.heard(String(decoding: data, as: UTF8.self)) }
        }
        service.terminationHandler = { [weak self] _ in DispatchQueue.main.async { self?.serviceStopped() } }
        do {
            try service.run()
            self.service = service
        } catch {
            fail(error.localizedDescription)
        }
    }

    /// The service prints its address once it is listening. Show that page.
    private func heard(_ text: String) {
        said += text
        guard address == nil, let found = said.range(of: #"http://127\.0\.0\.1:\d+/"#, options: .regularExpression),
              let url = URL(string: String(said[found])) else { return }
        address = url
        page.load(URLRequest(url: url))
    }

    private func serviceStopped() {
        if !quitting { fail("The measuring service stopped.\n\n" + String(said.suffix(600))) }
    }

    private func stopService() {
        quitting = true
        guard let service = service, service.isRunning else { return }
        service.terminate()                                     // the service saves what it remembers, then ends
        let deadline = Date().addingTimeInterval(3)
        while service.isRunning && Date() < deadline { usleep(50_000) }
        if service.isRunning { kill(service.processIdentifier, SIGKILL) }
    }

    private func fail(_ why: String) {
        let alert = NSAlert()
        alert.messageText = "Wifi ProMax could not start"
        alert.informativeText = why
        alert.runModal()
        NSApp.terminate(nil)
    }

    // MARK: the names of nearby networks

    /// macOS tells the names of Wi-Fi networks only to apps that may use Location.
    /// Without it the app still works; nearby networks just have no names.
    private func askForWifiNames() {
        location.delegate = self
        if location.authorizationStatus == .notDetermined {
            askedForLocation = true
            location.requestWhenInUseAuthorization()
        }
    }

    func locationManagerDidChangeAuthorization(_ manager: CLLocationManager) {
        // Allowed after the first scan already ran without names: scan once more.
        if askedForLocation && manager.authorizationStatus == .authorizedAlways {
            askedForLocation = false
            page.evaluateJavaScript("document.getElementById('scanBtn').click()")
        }
    }

    // MARK: the window

    private func showWindow() {
        page = WKWebView(frame: .zero, configuration: WKWebViewConfiguration())
        page.navigationDelegate = self
        if #available(macOS 12.0, *) { page.underPageBackgroundColor = dark }
        page.loadHTMLString("""
            <body style="margin:0;height:100vh;display:grid;place-items:center;background:#14191D;color:#B2BABF;font:16px system-ui">
            Starting Wifi ProMax…</body>
            """, baseURL: nil)
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1100, height: 820),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        window.title = "Wifi ProMax"
        window.isReleasedWhenClosed = false
        window.minSize = NSSize(width: 420, height: 480)
        window.backgroundColor = dark
        window.contentView = page
        window.center()
        window.setFrameAutosaveName("Wifi ProMax")
        window.makeKeyAndOrderFront(nil)
    }

    /// The window shows only the app's own page. Any other link opens in the browser.
    func webView(_ view: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url = action.request.url else { return decisionHandler(.cancel) }
        let ours = url.scheme == "about" || (address != nil && url.host == address?.host && url.port == address?.port)
        if !ours && (url.scheme == "http" || url.scheme == "https") { NSWorkspace.shared.open(url) }
        decisionHandler(ours ? .allow : .cancel)
    }

    @objc private func reload() { page.reload() }

    private func menu() -> NSMenu {
        func item(_ title: String, _ action: Selector?, _ key: String = "") -> NSMenuItem {
            NSMenuItem(title: title, action: action, keyEquivalent: key)
        }
        let menus: [(String, [NSMenuItem])] = [
            ("Wifi ProMax", [item("About Wifi ProMax", #selector(NSApplication.orderFrontStandardAboutPanel(_:))), .separator(),
                             item("Hide Wifi ProMax", #selector(NSApplication.hide(_:)), "h"), .separator(),
                             item("Quit Wifi ProMax", #selector(NSApplication.terminate(_:)), "q")]),
            ("Edit", [item("Undo", Selector(("undo:")), "z"), item("Redo", Selector(("redo:")), "Z"), .separator(),
                      item("Cut", #selector(NSText.cut(_:)), "x"), item("Copy", #selector(NSText.copy(_:)), "c"),
                      item("Paste", #selector(NSText.paste(_:)), "v"), item("Select All", #selector(NSText.selectAll(_:)), "a")]),
            ("View", [item("Reload", #selector(reload), "r")]),
            ("Window", [item("Minimize", #selector(NSWindow.performMiniaturize(_:)), "m"),
                        item("Zoom", #selector(NSWindow.performZoom(_:))),
                        item("Close", #selector(NSWindow.performClose(_:)), "w")]),
        ]
        let bar = NSMenu()
        for (title, items) in menus {
            let top = NSMenuItem()
            top.submenu = NSMenu(title: title)
            items.forEach { top.submenu!.addItem($0) }
            bar.addItem(top)
        }
        return bar
    }
}

let delegate = App()
NSApplication.shared.delegate = delegate
NSApplication.shared.setActivationPolicy(.regular)
NSApplication.shared.run()
