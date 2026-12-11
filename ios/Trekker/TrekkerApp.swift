import SwiftUI
import UIKit
import WebKit
import CoreLocation
import AuthenticationServices

/* Trekker for iPhone (2026-12-11). Same idea as the Android app (android/.../MainActivity.java):
   the app page (index.html + img/icons) is bundled inside the app and served from tkapp://local/,
   links to other sites open outside (Safari, Google Maps, WhatsApp, phone), Google/Apple sign-in runs in
   Apple's secure sign-in sheet and comes back as trekker://auth?code=… → window.tkAuthBack(code, err). */

@main
struct TrekkerApp: App {
    var body: some Scene {
        WindowGroup {
            ZStack {
                Color(red: 15 / 255, green: 23 / 255, blue: 42 / 255).ignoresSafeArea()
                WebHost().onOpenURL { WebController.shared.handleAuth($0) }
            }
            .preferredColorScheme(.dark)
        }
    }
}

struct WebHost: UIViewRepresentable {
    func makeUIView(context: Context) -> WKWebView { WebController.shared.web }
    func updateUIView(_ v: WKWebView, context: Context) {}
}

final class WebController: NSObject, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler,
    CLLocationManagerDelegate, ASWebAuthenticationPresentationContextProviding {
    static let shared = WebController()
    static let scheme = "tkapp"
    let web: WKWebView
    private var ready = false
    private var pendingJS: String?
    private let loc = CLLocationManager()
    private var geoWaiting: [Int] = []
    private var authSession: ASWebAuthenticationSession?

    override init() {
        let cfg = WKWebViewConfiguration()
        cfg.setURLSchemeHandler(LocalFiles(), forURLScheme: WebController.scheme)
        cfg.allowsInlineMediaPlayback = true
        cfg.mediaTypesRequiringUserActionForPlayback = []
        cfg.userContentController.addUserScript(WKUserScript(source: WebController.geoShim,
            injectionTime: .atDocumentStart, forMainFrameOnly: true))
        web = WKWebView(frame: .zero, configuration: cfg)
        super.init()
        cfg.userContentController.add(self, name: "tkGeo")
        web.navigationDelegate = self
        web.uiDelegate = self
        web.isOpaque = false
        web.backgroundColor = UIColor(red: 15 / 255, green: 23 / 255, blue: 42 / 255, alpha: 1)
        web.scrollView.backgroundColor = web.backgroundColor
        web.scrollView.bounces = false
        web.allowsLinkPreview = false
        loc.delegate = self
        web.load(URLRequest(url: URL(string: "\(WebController.scheme)://local/index.html")!))
    }

    // MARK: links: our own pages stay inside, everything else opens outside
    func webView(_ v: WKWebView, decidePolicyFor a: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let u = a.request.url else { return decisionHandler(.cancel) }
        let s = u.scheme?.lowercased() ?? ""
        if s == WebController.scheme || s == "about" || s == "data" || s == "blob" { return decisionHandler(.allow) }
        if a.targetFrame?.isMainFrame == false && (s == "https" || s == "http") { return decisionHandler(.allow) } // embeds (maps, video)
        decisionHandler(.cancel)
        if u.path.hasSuffix("/auth/v1/authorize") { signIn(u); return }
        if s == "trekker" { handleAuth(u); return }
        UIApplication.shared.open(u)
    }

    // window.open(…, '_blank') → outside too
    func webView(_ v: WKWebView, createWebViewWith c: WKWebViewConfiguration, for a: WKNavigationAction, windowFeatures f: WKWindowFeatures) -> WKWebView? {
        if let u = a.request.url { UIApplication.shared.open(u) }
        return nil
    }

    func webView(_ v: WKWebView, didFinish n: WKNavigation!) {
        ready = true
        if let js = pendingJS { pendingJS = nil; DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) { v.evaluateJavaScript(js) } }
    }

    // the page can be dropped by iOS when memory is low: load it again instead of a blank screen
    func webViewWebContentProcessDidTerminate(_ v: WKWebView) { ready = false; v.reload() }

    // MARK: sign-in (Supabase → Google/Apple → gotrekker.app/auth/ → trekker://auth?code=…)
    private func signIn(_ u: URL) {
        let s = ASWebAuthenticationSession(url: u, callbackURLScheme: "trekker") { [weak self] back, err in
            if let back = back { self?.handleAuth(back) }
            else { self?.run("window.tkAuthBack&&window.tkAuthBack('','cancelled')") }
            self?.authSession = nil
        }
        s.presentationContextProvider = self
        s.prefersEphemeralWebBrowserSession = false
        authSession = s
        s.start()
    }

    func presentationAnchor(for s: ASWebAuthenticationSession) -> ASPresentationAnchor {
        UIApplication.shared.connectedScenes.compactMap { ($0 as? UIWindowScene)?.keyWindow }.first ?? ASPresentationAnchor()
    }

    func handleAuth(_ u: URL) {
        guard u.scheme == "trekker", u.host == "auth" else { return }
        let q = URLComponents(url: u, resolvingAgainstBaseURL: false)?.queryItems ?? []
        let code = q.first { $0.name == "code" }?.value ?? ""
        let err = q.first { $0.name == "error_description" }?.value ?? ""
        run("window.tkAuthBack&&window.tkAuthBack(\(jsString(code)),\(jsString(err)))")
    }

    private func run(_ js: String) {
        DispatchQueue.main.async {
            if self.ready { self.web.evaluateJavaScript(js) } else { self.pendingJS = js }
        }
    }

    private func jsString(_ s: String) -> String {
        let d = try? JSONSerialization.data(withJSONObject: [s])
        let a = d.flatMap { String(data: $0, encoding: .utf8) } ?? "[\"\"]"
        return String(a.dropFirst().dropLast())
    }

    // MARK: location: one native permission prompt (no second "tkapp://local wants your location" prompt)
    static let geoShim = """
    (function(){var cb={},n=0;
    window.__tkGeo=function(id,ok,a,b,c){var f=cb[id];delete cb[id];if(!f)return;
     if(ok)f[0]({coords:{latitude:a,longitude:b,accuracy:c,altitude:null,altitudeAccuracy:null,heading:null,speed:null},timestamp:Date.now()});
     else if(f[1])f[1]({code:a,message:a===1?'denied':'unavailable',PERMISSION_DENIED:1,POSITION_UNAVAILABLE:2,TIMEOUT:3});};
    var g={getCurrentPosition:function(s,e){var id=++n;cb[id]=[s,e];window.webkit.messageHandlers.tkGeo.postMessage(id);},
     watchPosition:function(s,e){this.getCurrentPosition(s,e);return 0;},clearWatch:function(){}};
    try{Object.defineProperty(navigator,'geolocation',{value:g,configurable:true});}catch(x){}})();
    """

    func userContentController(_ c: WKUserContentController, didReceive m: WKScriptMessage) {
        guard m.name == "tkGeo", let id = m.body as? Int else { return }
        geoWaiting.append(id)
        switch loc.authorizationStatus {
        case .notDetermined: loc.requestWhenInUseAuthorization()
        case .denied, .restricted: geoAnswer(nil, code: 1)
        default: loc.requestLocation()
        }
    }

    func locationManagerDidChangeAuthorization(_ m: CLLocationManager) {
        guard !geoWaiting.isEmpty else { return }
        switch m.authorizationStatus {
        case .notDetermined: break
        case .denied, .restricted: geoAnswer(nil, code: 1)
        default: m.requestLocation()
        }
    }

    func locationManager(_ m: CLLocationManager, didUpdateLocations l: [CLLocation]) { geoAnswer(l.last, code: 0) }
    func locationManager(_ m: CLLocationManager, didFailWithError e: Error) {
        geoAnswer(nil, code: (e as? CLError)?.code == .denied ? 1 : 2)
    }

    private func geoAnswer(_ p: CLLocation?, code: Int) {
        let ids = geoWaiting; geoWaiting = []
        for id in ids {
            if let p = p {
                run("window.__tkGeo(\(id),true,\(p.coordinate.latitude),\(p.coordinate.longitude),\(p.horizontalAccuracy))")
            } else { run("window.__tkGeo(\(id),false,\(code))") }
        }
    }
}

/* Serves the bundled www/ folder at tkapp://local/… (like WebViewAssetLoader on Android). */
final class LocalFiles: NSObject, WKURLSchemeHandler {
    private let root = Bundle.main.resourceURL!.appendingPathComponent("www").standardizedFileURL

    func webView(_ v: WKWebView, start t: WKURLSchemeTask) {
        guard let url = t.request.url else { return t.didFailWithError(URLError(.badURL)) }
        var path = url.path
        if path.isEmpty || path == "/" { path = "/index.html" }
        let file = root.appendingPathComponent(String(path.dropFirst())).standardizedFileURL
        guard file.path.hasPrefix(root.path + "/"), let data = try? Data(contentsOf: file) else {
            t.didReceive(HTTPURLResponse(url: url, statusCode: 404, httpVersion: "HTTP/1.1", headerFields: [:])!)
            t.didReceive(Data()); t.didFinish(); return
        }
        let head = ["Content-Type": LocalFiles.mime(file.pathExtension), "Content-Length": "\(data.count)", "Cache-Control": "no-cache"]
        t.didReceive(HTTPURLResponse(url: url, statusCode: 200, httpVersion: "HTTP/1.1", headerFields: head)!)
        t.didReceive(data)
        t.didFinish()
    }

    func webView(_ v: WKWebView, stop t: WKURLSchemeTask) {}

    static func mime(_ ext: String) -> String {
        switch ext.lowercased() {
        case "html": return "text/html; charset=utf-8"
        case "js": return "text/javascript; charset=utf-8"
        case "css": return "text/css; charset=utf-8"
        case "json", "webmanifest": return "application/json"
        case "png": return "image/png"
        case "jpg", "jpeg": return "image/jpeg"
        case "webp": return "image/webp"
        case "svg": return "image/svg+xml"
        case "gif": return "image/gif"
        default: return "application/octet-stream"
        }
    }
}
