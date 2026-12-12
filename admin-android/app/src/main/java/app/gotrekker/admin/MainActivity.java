package app.gotrekker.admin;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ContentValues;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.hardware.biometrics.BiometricManager;
import android.hardware.biometrics.BiometricPrompt;
import android.os.CancellationSignal;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.graphics.Color;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.provider.MediaStore;
import android.util.Base64;
import android.view.WindowInsets;
import android.webkit.CookieManager;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.Toast;
import android.window.OnBackInvokedDispatcher;

import androidx.webkit.JavaScriptReplyProxy;
import androidx.webkit.ScriptHandler;
import androidx.webkit.WebViewCompat;
import androidx.webkit.WebViewFeature;

import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.OutputStream;
import java.util.HashSet;
import java.util.Locale;
import java.util.Set;

/**
 * Trekker Admin: a locked-down window around the LIVE admin page, so admin changes need no new APK.
 * No secrets live here: login (password + 2-step code) happens on the live page itself.
 * Only our own site may load in the window; every other link opens in the phone's browser / Maps app.
 */
public class MainActivity extends Activity {
    static final String ADMIN_URL = "https://gotrekker.app/admin/";
    private static final Set<String> APP_HOSTS = new HashSet<>(java.util.Arrays.asList(
            "gotrekker.app", "www.gotrekker.app", "trekker-app.github.io"));
    private static final int REQ_FILE = 2;

    private WebView web;
    private UpdateGate gate;
    private ValueCallback<Uri[]> fileCb;
    private FrameLayout root;
    private View lockView;
    private boolean authing, pauseLock;
    private long pausedAt, lastTouch = SystemClock.elapsedRealtime();
    private ScriptHandler stateScript;
    private Set<String> origins;
    private final Handler ui = new Handler(Looper.getMainLooper());

    /* «Trust this device» (Ahmed 2026-12-12): after one full login (password + 2-step code) the admin opens with
       fingerprint / face (or the phone's PIN) instead of signing out after 20 minutes of no use.
       Locks: every start, after 1 minute away, after 20 minutes without a touch. Trust ends by itself after 30 days
       (then the normal full login comes back), or from the admin menu. The login itself stays the Supabase one (aal2). */
    static final long AWAY_LOCK = 60_000, IDLE_LOCK = 20 * 60_000, TRUST_DAYS_MS = 30L * 24 * 3600_000;

    static boolean isAppUrl(Uri u) {
        return u != null && "https".equals(u.getScheme()) && APP_HOSTS.contains(u.getHost());
    }

    private boolean ar() { return "ar".equals(Locale.getDefault().getLanguage()); }

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        web = new WebView(this);
        // Android 15+ draws edge-to-edge: keep the page clear of the status bar, navigation bar and keyboard.
        root = new FrameLayout(this);
        root.setBackgroundColor(Color.parseColor("#0D172A"));
        root.addView(web, new FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
            root.setOnApplyWindowInsetsListener((v, in) -> {
                Insets b = in.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                Insets k = in.getInsets(WindowInsets.Type.ime());
                v.setPadding(b.left, b.top, b.right, Math.max(b.bottom, k.bottom));
                return WindowInsets.CONSUMED;
            });
        }
        setContentView(root);
        if (Build.VERSION.SDK_INT >= 33)
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(OnBackInvokedDispatcher.PRIORITY_DEFAULT, this::handleBack);

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setAllowFileAccess(false);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setSupportMultipleWindows(false);   // window.open / target=_blank come to shouldOverrideUrlLoading below
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setUserAgentString(s.getUserAgentString() + " TrekkerAdminAndroid/" + BuildConfig.VERSION_CODE);
        CookieManager.getInstance().setAcceptCookie(true);

        setupBridge();

        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                String sc = u.getScheme() == null ? "" : u.getScheme();
                if (!r.isForMainFrame()) return !(sc.equals("https") || sc.equals("http") || sc.equals("about") || sc.equals("blob") || sc.equals("data"));
                if (isAppUrl(u)) return false;
                // our own site over http:// → always upgrade to https://
                if ("http".equals(sc) && APP_HOSTS.contains(u.getHost())) { v.loadUrl(u.buildUpon().scheme("https").build().toString()); return true; }
                openOutside(u);
                return true;
            }

            @Override
            public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
                if (r.isForMainFrame()) showOffline();
            }
        });

        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams p) {
                if (fileCb != null) fileCb.onReceiveValue(null);
                fileCb = cb;
                try {
                    Intent i = p.createIntent();
                    if (p.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE) i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
                    startActivityForResult(i, REQ_FILE);
                } catch (ActivityNotFoundException e) {
                    fileCb = null;
                    return false;
                }
                return true;
            }
        });

        // A normal (non-blob) download link: hand it to the phone's browser.
        web.setDownloadListener((url, ua, cd, mime, len) -> {
            Uri u = Uri.parse(url);
            if ("https".equals(u.getScheme())) openOutside(u);
        });

        if (state != null) web.restoreState(state);
        else web.loadUrl(ADMIN_URL);
        gate = new UpdateGate(this);   // checked in onResume
        if (trusted()) lock();
        ui.postDelayed(idleTick, 30_000);
    }

    private SharedPreferences tp() { return getSharedPreferences("tk_trust", MODE_PRIVATE); }

    private boolean bioReady() {
        if (Build.VERSION.SDK_INT < 30) return false;
        try {
            BiometricManager m = getSystemService(BiometricManager.class);
            return m != null && m.canAuthenticate(AUTH) == BiometricManager.BIOMETRIC_SUCCESS;
        } catch (Throwable t) { return false; }
    }
    private static final int AUTH = Build.VERSION.SDK_INT >= 30
            ? BiometricManager.Authenticators.BIOMETRIC_WEAK | BiometricManager.Authenticators.DEVICE_CREDENTIAL : 0;

    /** Trusted = turned on, not older than 30 days, and the phone still has a fingerprint / face / PIN. */
    private boolean trusted() {
        long at = tp().getLong("at", 0);
        if (at == 0) return false;
        if (System.currentTimeMillis() - at > TRUST_DAYS_MS || !bioReady()) { setTrust(false); return false; }
        return true;
    }

    private void setTrust(boolean on) {
        tp().edit().putLong("at", on ? System.currentTimeMillis() : 0).apply();
        publishState();
    }

    /** The page reads window.TK_APK before its own scripts run (used for the 20-minute rule and the menu button). */
    private void publishState() {
        if (origins == null || !WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)) return;
        long at = tp().getLong("at", 0);
        boolean t = at != 0 && System.currentTimeMillis() - at <= TRUST_DAYS_MS && bioReady();
        String js = "window.TK_APK={v:" + BuildConfig.VERSION_CODE + ",bio:" + bioReady() + ",trusted:" + t + "};";
        try { if (stateScript != null) stateScript.remove(); } catch (Throwable ignored) { }
        stateScript = WebViewCompat.addDocumentStartJavaScript(web, js, origins);
    }

    private interface Done { void run(boolean ok); }

    private void askBio(String title, Done done) {
        if (Build.VERSION.SDK_INT < 30 || !bioReady()) { done.run(false); return; }
        authing = true;
        BiometricPrompt p = new BiometricPrompt.Builder(this)
                .setTitle(title)
                .setSubtitle(ar() ? "بصمة الإصبع أو الوجه أو رمز الهاتف" : "Fingerprint, face or phone PIN")
                .setAllowedAuthenticators(AUTH)
                .build();
        p.authenticate(new CancellationSignal(), getMainExecutor(), new BiometricPrompt.AuthenticationCallback() {
            @Override public void onAuthenticationSucceeded(BiometricPrompt.AuthenticationResult r) { authing = false; done.run(true); }
            @Override public void onAuthenticationError(int code, CharSequence msg) { authing = false; done.run(false); }
        });
    }

    private void lock() {
        pauseLock = false;
        if (lockView != null) return;
        int gold = Color.parseColor("#D4AF37");
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setGravity(Gravity.CENTER);
        box.setBackgroundColor(Color.parseColor("#0D172A"));
        box.setClickable(true);   // nothing behind the lock can be touched
        TextView logo = new TextView(this);
        logo.setText("Trekker Admin"); logo.setTextColor(gold); logo.setTextSize(28);
        logo.setTypeface(Typeface.DEFAULT_BOLD); logo.setGravity(Gravity.CENTER);
        box.addView(logo);
        TextView t = new TextView(this);
        t.setText(ar() ? "اللوحة مقفلة" : "Admin is locked");
        t.setTextColor(Color.parseColor("#B8B8C0")); t.setTextSize(16); t.setGravity(Gravity.CENTER);
        t.setPadding(0, dp(12), 0, 0);
        box.addView(t);
        TextView b = new TextView(this);
        b.setText(ar() ? "افتح بالبصمة" : "Unlock");
        b.setTextColor(Color.parseColor("#0D172A")); b.setTextSize(17); b.setTypeface(Typeface.DEFAULT_BOLD);
        b.setGravity(Gravity.CENTER); b.setPadding(dp(40), dp(15), dp(40), dp(15));
        GradientDrawable bg = new GradientDrawable(); bg.setColor(gold); bg.setCornerRadius(dp(28)); b.setBackground(bg);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.topMargin = dp(36); b.setLayoutParams(lp);
        b.setOnClickListener(v -> unlock());
        box.addView(b);
        lockView = box;
        root.addView(box, new FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
    }

    private void unlock() {
        if (authing) return;
        if (!trusted()) { removeLock(); return; }   // trust ended: the page's own login rules take over
        askBio(ar() ? "افتح لوحة Trekker" : "Unlock Trekker Admin", ok -> { if (ok) removeLock(); });
    }

    private void removeLock() {
        if (lockView != null) { root.removeView(lockView); lockView = null; }
        lastTouch = SystemClock.elapsedRealtime();
    }

    private int dp(float v) { return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics()); }

    private final Runnable idleTick = new Runnable() {
        @Override public void run() {
            if (lockView == null && !authing && trusted() && SystemClock.elapsedRealtime() - lastTouch > IDLE_LOCK) lock();
            ui.postDelayed(this, 30_000);
        }
    };

    @Override
    public boolean dispatchTouchEvent(MotionEvent e) {
        lastTouch = SystemClock.elapsedRealtime();
        return super.dispatchTouchEvent(e);
    }

    /**
     * Bridge to the page, only on our own https origins:
     *  - the admin saves Excel/CSV/JSON through <a download href="blob:…">, which a WebView cannot download,
     *    so a small script reads the file and hands it here, and it is saved to Downloads;
     *  - «trust this device» on / off from the admin menu.
     */
    private void setupBridge() {
        if (!WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)
                || !WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)) return;
        origins = new HashSet<>();
        for (String h : APP_HOSTS) origins.add("https://" + h);
        WebViewCompat.addWebMessageListener(web, "TkAdmin", origins, (view, msg, origin, main, reply) -> {
            if (!main) return;
            try {
                JSONObject j = new JSONObject(msg.getData());
                String type = j.optString("t");
                if ("file".equals(type)) saveFromPage(j);
                else if ("trust".equals(type)) askBio(ar() ? "ثق بهذا الجهاز" : "Trust this device", ok -> {
                    if (ok) setTrust(true);
                    answer(reply, "trust", ok);
                });
                else if ("untrust".equals(type)) { setTrust(false); answer(reply, "untrust", true); }
            } catch (Exception ignored) { }
        });
        String js = "(function(){if(window.__tkDL)return;window.__tkDL=1;var oc=HTMLAnchorElement.prototype.click;"
                + "HTMLAnchorElement.prototype.click=function(){var h=this.href||'';"
                + "if(this.hasAttribute('download')&&h.indexOf('blob:')===0&&window.TkAdmin){var n=this.getAttribute('download')||'file';"
                + "fetch(h).then(function(r){return r.blob()}).then(function(b){var f=new FileReader();"
                + "f.onload=function(){TkAdmin.postMessage(JSON.stringify({t:'file',name:n,data:f.result}))};f.readAsDataURL(b)});return}"
                + "return oc.apply(this,arguments)}})();";
        WebViewCompat.addDocumentStartJavaScript(web, js, origins);
        publishState();
    }

    private void answer(JavaScriptReplyProxy reply, String t, boolean ok) {
        try {
            JSONObject o = new JSONObject();
            o.put("t", t); o.put("ok", ok); o.put("trusted", trusted()); o.put("bio", bioReady());
            reply.postMessage(o.toString());
        } catch (Exception ignored) { }
    }

    private void saveFromPage(JSONObject j) {
        String name = j.optString("name", "trekker-admin-file");
        String data = j.optString("data", "");
        String mime = "application/octet-stream";
        int comma = data.indexOf(',');
        if (data.startsWith("data:") && comma > 0) {
            String head = data.substring(5, comma);
            int semi = head.indexOf(';');
            if (semi > 0) mime = head.substring(0, semi); else if (head.length() > 0) mime = head;
            data = data.substring(comma + 1);
        }
        final byte[] bytes = Base64.decode(data, Base64.DEFAULT);
        final String fname = name.replaceAll("[\\\\/:*?\"<>|]", "_");
        final String fmime = mime;
        new Thread(() -> {
            boolean ok = save(fname, fmime, bytes);
            runOnUiThread(() -> Toast.makeText(this, ok
                    ? (ar() ? "تم الحفظ في التنزيلات: " : "Saved to Downloads: ") + fname
                    : (ar() ? "تعذّر حفظ الملف" : "Could not save the file"), Toast.LENGTH_LONG).show());
        }).start();
    }

    private boolean save(String name, String mime, byte[] bytes) {
        try {
            if (Build.VERSION.SDK_INT >= 29) {
                ContentValues cv = new ContentValues();
                cv.put(MediaStore.Downloads.DISPLAY_NAME, name);
                cv.put(MediaStore.Downloads.MIME_TYPE, mime);
                cv.put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS + "/Trekker Admin");
                Uri u = getContentResolver().insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, cv);
                if (u == null) return false;
                try (OutputStream o = getContentResolver().openOutputStream(u)) { o.write(bytes); }
                return true;
            }
            File dir = getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS);
            if (dir == null) return false;
            try (FileOutputStream o = new FileOutputStream(new File(dir, name))) { o.write(bytes); }
            return true;
        } catch (Exception e) { return false; }
    }

    private void showOffline() {
        String t = ar() ? "لا يوجد اتصال بالإنترنت" : "No internet connection";
        String b = ar() ? "تحقّق من الاتصال ثم أعد المحاولة." : "Check your connection and try again.";
        String r = ar() ? "إعادة المحاولة" : "Try again";
        String html = "<!DOCTYPE html><html dir='" + (ar() ? "rtl" : "ltr") + "'><head><meta name='viewport' content='width=device-width,initial-scale=1'>"
                + "<style>body{margin:0;height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;background:#0D172A;color:#fff;font-family:sans-serif;text-align:center;padding:24px;box-sizing:border-box}"
                + "h1{color:#D4AF37;font-size:26px;margin:0 0 24px}h2{font-size:19px;margin:0 0 8px}p{color:#B8B8C0;margin:0 0 28px}"
                + "a{background:#D4AF37;color:#0D172A;font-weight:bold;text-decoration:none;padding:14px 36px;border-radius:28px}</style></head>"
                + "<body><h1>Trekker Admin</h1><h2>" + t + "</h2><p>" + b + "</p><a href='" + ADMIN_URL + "'>" + r + "</a></body></html>";
        web.loadDataWithBaseURL(null, html, "text/html", "UTF-8", null);
    }

    private void openOutside(Uri u) {
        String sc = u.getScheme() == null ? "" : u.getScheme();
        if (!(sc.equals("https") || sc.equals("http") || sc.equals("mailto") || sc.equals("tel") || sc.equals("geo") || sc.equals("whatsapp"))) return;
        Intent i = new Intent(sc.equals("tel") ? Intent.ACTION_DIAL : Intent.ACTION_VIEW, u);
        String h = u.getHost() == null ? "" : u.getHost();
        String p = u.getPath() == null ? "" : u.getPath();
        if ((h.endsWith("google.com") && p.startsWith("/maps")) || h.equals("maps.google.com") || h.equals("maps.app.goo.gl")) {
            try { startActivity(new Intent(Intent.ACTION_VIEW, u).setPackage("com.google.android.apps.maps")); return; }
            catch (ActivityNotFoundException ignored) { }
        }
        try { startActivity(i); } catch (ActivityNotFoundException ignored) { }
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (!gate.blocking()) gate.check();
        if (authing) return;
        boolean away = pausedAt > 0 && SystemClock.elapsedRealtime() - pausedAt > AWAY_LOCK;
        pausedAt = 0;
        if (!trusted()) { removeLock(); return; }
        if (lockView == null) return;
        if (pauseLock && !away) removeLock(); else ui.post(this::unlock);
    }

    @Override
    protected void onPause() {
        super.onPause();
        CookieManager.getInstance().flush();
        if (authing) return;
        pausedAt = SystemClock.elapsedRealtime();
        // cover the admin so the recent-apps preview shows the lock, not the data
        if (trusted() && lockView == null) { lock(); pauseLock = true; }
    }

    @Override
    protected void onActivityResult(int code, int result, Intent data) {
        if (code != REQ_FILE || fileCb == null) return;
        Uri[] out = null;
        if (result == RESULT_OK && data != null) {
            if (data.getClipData() != null) {
                int n = data.getClipData().getItemCount();
                out = new Uri[n];
                for (int k = 0; k < n; k++) out[k] = data.getClipData().getItemAt(k).getUri();
            } else if (data.getData() != null) out = new Uri[]{data.getData()};
        }
        fileCb.onReceiveValue(out);
        fileCb = null;
    }

    @Override
    public void onBackPressed() { handleBack(); }

    // Back key: close an open window in the admin first, then the previous page, then put the app in the background.
    private void handleBack() {
        if (gate != null && gate.blocking()) { finish(); return; }
        if (lockView != null) { moveTaskToBack(true); return; }
        web.evaluateJavascript("(function(){var m=document.getElementById('modal');if(m&&m.innerHTML.trim()&&window.closeM){closeM();return '1'}"
                + "return '0'})()", v -> {
            if ("\"1\"".equals(v)) return;
            if (web.canGoBack()) web.goBack();
            else moveTaskToBack(true);
        });
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        web.saveState(out);
    }
}
