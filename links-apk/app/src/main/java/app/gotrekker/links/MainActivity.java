package app.gotrekker.links;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.os.Bundle;
import android.webkit.JavascriptInterface;
import android.widget.Toast;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import androidx.webkit.WebViewAssetLoader;

/** Trekker Links: a private helper that sends shared TikTok / Instagram links to Trekker's trend list. */
public class MainActivity extends Activity {
    static final String HOST = "appassets.androidplatform.net";
    protected WebView web;

    /** "list" for the app screen, "share" for the small window opened from the share menu. */
    protected String mode() { return "list"; }
    protected String sharedText() { return ""; }
    protected java.util.List<android.net.Uri> sharedFiles() { return null; }

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        try { if (IgWatch.on(this)) IgWatch.schedule(this); } catch (Throwable ignored) { }   // listen again after a reboot / app update
        web = new WebView(this);
        if (mode().equals("share")) web.setBackgroundColor(Color.TRANSPARENT);
        setContentView(web);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        final String text = sharedText();
        final java.util.List<android.net.Uri> files = sharedFiles();
        web.addJavascriptInterface(new Object() {
            @JavascriptInterface public String shared() { return text == null ? "" : text; }
            @JavascriptInterface public void close() { runOnUiThread(() -> finish()); }
            /* drop gallery files already sent before (same content); returns how many were dropped / are left */
            @JavascriptInterface public String dupCheck() {
                if (files == null) return "{\"removed\":0,\"left\":0}";
                int removed = 0;
                for (java.util.Iterator<android.net.Uri> it = files.iterator(); it.hasNext(); ) {
                    if (Dedup.seen(MainActivity.this, Dedup.hash(MainActivity.this, it.next()))) { it.remove(); removed++; }
                }
                return "{\"removed\":" + removed + ",\"left\":" + files.size() + "}";
            }
            /* auto-send of Instagram downloads (IgWatch) */
            @JavascriptInterface public void setKey(String k) { IgWatch.setKey(MainActivity.this, k); }
            @JavascriptInterface public String watchState() { return !IgWatch.on(MainActivity.this) ? "off" : (havePerm() ? "on" : "noperm"); }
            @JavascriptInterface public void watchOn(boolean v) { runOnUiThread(() -> {
                if (!v) { IgWatch.enable(MainActivity.this, false); refresh(); return; }
                if (havePerm()) { IgWatch.enable(MainActivity.this, true); refresh(); return; }
                if (android.os.Build.VERSION.SDK_INT >= 33) requestPermissions(new String[]{"android.permission.READ_MEDIA_VIDEO", "android.permission.READ_MEDIA_IMAGES"}, 7);
                else if (android.os.Build.VERSION.SDK_INT >= 23) requestPermissions(new String[]{"android.permission.READ_EXTERNAL_STORAGE"}, 7);
            }); }
            @JavascriptInterface public int fileCount() { return files == null ? 0 : files.size(); }
            /* after the row is saved: get the video (or the shared files) in the background and upload it */
            @JavascriptInterface public void media(String id, String key, String url) {
                try {
                    if (mode().equals("share")) {
                        /* the card closes at once; a small background service (notification «يرفع…») does the upload */
                        Intent i = new Intent(MainActivity.this, UploadService.class)
                                .putExtra("id", Long.parseLong(id)).putExtra("key", key).putExtra("url", url);
                        if (files != null && !files.isEmpty()) {
                            android.content.ClipData cd = android.content.ClipData.newRawUri("v", files.get(0));
                            for (int k = 1; k < files.size(); k++) cd.addItem(new android.content.ClipData.Item(files.get(k)));
                            i.setClipData(cd); i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                        }
                        if (android.os.Build.VERSION.SDK_INT >= 26) startForegroundService(i); else startService(i);
                        runOnUiThread(() -> { Toast.makeText(getApplicationContext(), "✓ انحفظ، يرفع ورا", Toast.LENGTH_SHORT).show(); finish(); });
                        return;
                    }
                    /* in the app screen the list just refreshes */
                    Runnable after = mode().equals("share") ? (Runnable) MainActivity.this::finish
                            : () -> web.evaluateJavascript("window.__tkDone?window.__tkDone():(typeof list==='function'&&list())", null);
                    Fetcher.start(MainActivity.this, Long.parseLong(id), key, url, files, after);
                } catch (Exception ignored) { }
            }
            /* Instagram sign-in done by Ahmed himself inside the app (kept on the phone only) */
            /* keep the screen on while the Instagram queue runs */
            @JavascriptInterface public void awake(boolean on) { runOnUiThread(() -> {
                if (on) getWindow().addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
                else getWindow().clearFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON); }); }
            /* background Instagram queue (notification with «وقّف»; works with the screen off) */
            @JavascriptInterface public void igQueue(String key) { runOnUiThread(() -> {
                if (android.os.Build.VERSION.SDK_INT >= 33 && checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) != android.content.pm.PackageManager.PERMISSION_GRANTED)
                    requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS}, 1);
                Intent i = new Intent(MainActivity.this, QueueService.class).putExtra("key", key);
                if (android.os.Build.VERSION.SDK_INT >= 26) startForegroundService(i); else startService(i); }); }
            @JavascriptInterface public void igQueueStop() { startService(new Intent(MainActivity.this, QueueService.class).setAction("stop")); }
            @JavascriptInterface public boolean igRunning() { return QueueService.running; }
            @JavascriptInterface public String igStatus() { return QueueService.status; }
            @JavascriptInterface public boolean igFree() { return IgPace.free(MainActivity.this); }
            @JavascriptInterface public void igMark() { IgPace.mark(MainActivity.this); }
            @JavascriptInterface public boolean igIn() { return IgLoginActivity.signedIn(); }
            @JavascriptInterface public void igLogin() { runOnUiThread(() -> startActivity(new Intent(MainActivity.this, IgLoginActivity.class))); }
            @JavascriptInterface public void igOut() { runOnUiThread(IgLoginActivity::signOut); }
            /* small system toast that stays over TikTok after the window closes */
            @JavascriptInterface public void done(String msg) { runOnUiThread(() -> {
                Toast.makeText(getApplicationContext(), msg, Toast.LENGTH_SHORT).show(); finish(); }); }
        }, "TkLinks");
        final WebViewAssetLoader loader = new WebViewAssetLoader.Builder().setDomain(HOST)
                .addPathHandler("/assets/", new WebViewAssetLoader.AssetsPathHandler(this)).build();
        web.setWebViewClient(new WebViewClient() {
            @Override public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
                return loader.shouldInterceptRequest(r.getUrl());
            }
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                if (r.getUrl().getHost() != null && r.getUrl().getHost().equals(HOST)) return false;
                try { startActivity(new Intent(Intent.ACTION_VIEW, r.getUrl())); } catch (Exception ignored) { }
                return true;
            }
        });
        web.loadUrl("https://" + HOST + "/assets/index.html#" + mode());
    }

    @Override protected void onResume() {
        super.onResume();
        if (web != null && mode().equals("list")) web.evaluateJavascript("typeof igBar==='function'&&igBar()", null);
    }

    @Override public void onBackPressed() {
        if (mode().equals("list") && web.canGoBack()) web.goBack(); else super.onBackPressed();
    }

    boolean havePerm() {
        if (android.os.Build.VERSION.SDK_INT >= 33) return checkSelfPermission("android.permission.READ_MEDIA_VIDEO") == android.content.pm.PackageManager.PERMISSION_GRANTED;
        if (android.os.Build.VERSION.SDK_INT >= 23) return checkSelfPermission("android.permission.READ_EXTERNAL_STORAGE") == android.content.pm.PackageManager.PERMISSION_GRANTED;
        return true;
    }
    void refresh() { if (web != null) web.post(() -> web.evaluateJavascript("typeof watchBar==='function'&&watchBar()", null)); }
    @Override public void onRequestPermissionsResult(int code, String[] perms, int[] res) {
        super.onRequestPermissionsResult(code, perms, res);
        if (code == 7) {
            boolean ok = havePerm();
            try { if (ok) IgWatch.enable(this, true); } catch (Throwable ignored) { }
            Toast.makeText(getApplicationContext(), ok ? "✓ من الحين أي تنزيل من انستا ينرسل تلقائي" : "بدون صلاحية الصور والفيديو ما أقدر أشوف تنزيلات انستا", Toast.LENGTH_LONG).show();
            refresh();
        }
    }
}
