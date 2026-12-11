package app.gotrekker.trekker;

import android.Manifest;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.database.Cursor;
import android.provider.ContactsContract;
import android.provider.MediaStore;
import android.content.ContentValues;
import org.json.JSONArray;
import org.json.JSONObject;
import android.webkit.GeolocationPermissions;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.graphics.Color;
import android.graphics.Insets;
import android.view.WindowInsets;
import android.window.OnBackInvokedDispatcher;
import android.widget.FrameLayout;

import androidx.webkit.WebViewAssetLoader;

/** Trekker: shows the app bundled in assets/index.html, served from a secure local origin. */
public class MainActivity extends Activity {
    private static final String HOST = "appassets.androidplatform.net";
    private static final String START = "https://" + HOST + "/assets/index.html";
    private static final int REQ_LOC = 1, REQ_FILE = 2, REQ_CONTACT = 3, REQ_CONTACTS_PERM = 4, REQ_CAM = 5;
    private Uri camUri;

    private WebView web;
    private UpdateGate gate;
    private ValueCallback<Uri[]> fileCb;
    private GeolocationPermissions.Callback geoCb;
    private String geoOrigin;
    private boolean pageReady;
    private String pendingAuth;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        web = new WebView(this);
        // Android 15+ (target 35/36) always draws edge-to-edge: keep the page clear of the status bar,
        // navigation bar and keyboard by padding a holder view with the system insets.
        final FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Color.parseColor("#0F172A"));
        root.addView(web, new FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false); // same edge-to-edge behaviour on Android 11-16
            root.setOnApplyWindowInsetsListener((v, in) -> {
                Insets b = in.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                Insets k = in.getInsets(WindowInsets.Type.ime());
                v.setPadding(b.left, b.top, b.right, Math.max(b.bottom, k.bottom));
                return WindowInsets.CONSUMED;
            });
        }
        setContentView(root);
        // 2026-12-11 (Ahmed «وين اختفت»): since target SDK 36 (PR #84) Android 13+ no longer calls onBackPressed():
        // back closed the app straight away. The back key now comes through OnBackInvokedCallback (manifest
        // enableOnBackInvokedCallback="true"); onBackPressed below is only for Android 12 and older.
        if (Build.VERSION.SDK_INT >= 33)
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(OnBackInvokedDispatcher.PRIORITY_DEFAULT, this::handleBack);

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        // lets the in-app «leave Trekker?» dialog close the app
        web.addJavascriptInterface(new Object() {
            @JavascriptInterface public void exit() { runOnUiThread(() -> finish()); }
            /* system contact picker: the user picks one number; no READ_CONTACTS permission needed */
            /* whole contacts list so the user can pick several in the app (READ_CONTACTS, asked once) */
            @JavascriptInterface public void contacts() { runOnUiThread(() -> {
                if (BuildConfig.PLAY) web.evaluateJavascript("window.tkContactsNo&&window.tkContactsNo()", null);
                else if (hasContacts()) sendContacts();
                else if (Build.VERSION.SDK_INT >= 23) requestPermissions(new String[]{Manifest.permission.READ_CONTACTS}, REQ_CONTACTS_PERM);
            }); }
            @JavascriptInterface public void pickContact() { runOnUiThread(() -> {
                try { startActivityForResult(new Intent(Intent.ACTION_PICK, ContactsContract.CommonDataKinds.Phone.CONTENT_URI), REQ_CONTACT); }
                catch (ActivityNotFoundException ignored) { }
            }); }
        }, "TkAndroid");
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setGeolocationEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setSupportMultipleWindows(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_COMPATIBILITY_MODE);

        final WebViewAssetLoader loader = new WebViewAssetLoader.Builder()
                .setDomain(HOST)
                .addPathHandler("/assets/", new WebViewAssetLoader.AssetsPathHandler(this))
                .build();

        web.setWebViewClient(new WebViewClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
                return loader.shouldInterceptRequest(r.getUrl());
            }

            @Override
            public void onPageFinished(WebView v, String url) {
                pageReady = true;
                if (pendingAuth != null) { final String js = pendingAuth; pendingAuth = null; v.postDelayed(() -> web.evaluateJavascript(js, null), 400); }
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                if (HOST.equals(u.getHost())) return false;
                openOutside(u);
                return true;
            }
        });

        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onGeolocationPermissionsShowPrompt(String origin, GeolocationPermissions.Callback cb) {
                if (hasLocation()) { cb.invoke(origin, true, false); return; }
                geoOrigin = origin; geoCb = cb;
                if (Build.VERSION.SDK_INT >= 23)
                    requestPermissions(new String[]{Manifest.permission.ACCESS_FINE_LOCATION,
                            Manifest.permission.ACCESS_COARSE_LOCATION}, REQ_LOC);
            }

            @Override
            public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams p) {
                if (fileCb != null) fileCb.onReceiveValue(null);
                fileCb = cb;
                // «الكاميرا» in the app (input capture): open the camera directly; the photo is saved to the gallery (Android 10+, no permission needed)
                if (p.isCaptureEnabled() && Build.VERSION.SDK_INT >= 29) {
                    try {
                        ContentValues cv = new ContentValues();
                        cv.put(MediaStore.Images.Media.DISPLAY_NAME, "Trekker_" + System.currentTimeMillis() + ".jpg");
                        cv.put(MediaStore.Images.Media.MIME_TYPE, "image/jpeg");
                        cv.put(MediaStore.Images.Media.RELATIVE_PATH, "Pictures/Trekker");
                        camUri = getContentResolver().insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, cv);
                        Intent c = new Intent(MediaStore.ACTION_IMAGE_CAPTURE);
                        c.putExtra(MediaStore.EXTRA_OUTPUT, camUri);
                        c.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION | Intent.FLAG_GRANT_READ_URI_PERMISSION);
                        startActivityForResult(c, REQ_CAM);
                        return true;
                    } catch (Exception e) {
                        if (camUri != null) try { getContentResolver().delete(camUri, null, null); } catch (Exception ignored) { }
                        camUri = null; // fall back to the normal picker below
                    }
                }
                try {
                    Intent i = p.createIntent();
                    if (p.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE)
                        i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
                    startActivityForResult(i, REQ_FILE);
                } catch (ActivityNotFoundException e) {
                    fileCb = null;
                    return false;
                }
                return true;
            }
        });

        if (state != null) web.restoreState(state);
        else web.loadUrl(START);
        gate = new UpdateGate(this);   // checked in onResume
        deliverAuth(getIntent());
    }

    /* Google sign-in: the browser comes back with trekker://auth?code=… (see gotrekker.app/auth/); the page swaps the code for a session. */
    @Override
    protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        setIntent(i);
        deliverAuth(i);
    }

    private void deliverAuth(Intent i) {
        Uri d = i == null ? null : i.getData();
        if (d == null || !"trekker".equals(d.getScheme()) || !"auth".equals(d.getHost())) return;
        String code = d.getQueryParameter("code"), err = d.getQueryParameter("error_description");
        String js = "window.tkAuthBack&&window.tkAuthBack(" + JSONObject.quote(code == null ? "" : code) + "," + JSONObject.quote(err == null ? "" : err) + ")";
        i.setData(null);
        if (pageReady) web.evaluateJavascript(js, null);
        else pendingAuth = js;
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (!gate.blocking()) gate.check();
    }

    private boolean hasContacts() {
        return Build.VERSION.SDK_INT < 23 || checkSelfPermission(Manifest.permission.READ_CONTACTS) == PackageManager.PERMISSION_GRANTED;
    }

    private void sendContacts() {
        new Thread(() -> {
            JSONArray a = new JSONArray();
            try (Cursor c = getContentResolver().query(ContactsContract.CommonDataKinds.Phone.CONTENT_URI, new String[]{
                    ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME, ContactsContract.CommonDataKinds.Phone.NUMBER}, null, null,
                    ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME + " ASC")) {
                while (c != null && c.moveToNext() && a.length() < 5000) {
                    JSONObject o = new JSONObject();
                    o.put("name", c.getString(0) == null ? "" : c.getString(0));
                    o.put("tel", c.getString(1) == null ? "" : c.getString(1));
                    a.put(o);
                }
            } catch (Exception ignored) { }
            final String js = "window.tkContacts&&window.tkContacts(" + a.toString() + ")";
            runOnUiThread(() -> web.evaluateJavascript(js, null));
        }).start();
    }

    private boolean hasLocation() {
        return Build.VERSION.SDK_INT < 23
                || checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED
                || checkSelfPermission(Manifest.permission.ACCESS_COARSE_LOCATION) == PackageManager.PERMISSION_GRANTED;
    }

    private void openOutside(Uri u) {
        String sc = u.getScheme() == null ? "" : u.getScheme();
        Intent i;
        if (sc.equals("tel")) i = new Intent(Intent.ACTION_DIAL, u);
        else if (sc.equals("intent")) {
            try { i = Intent.parseUri(u.toString(), Intent.URI_INTENT_SCHEME); }
            catch (Exception e) { return; }
        } else i = new Intent(Intent.ACTION_VIEW, u);
        if (isMaps(u)) { openMaps(u, i); return; }
        try { startActivity(i); } catch (ActivityNotFoundException ignored) { }
    }

    private static boolean isMaps(Uri u) {
        String h = u.getHost() == null ? "" : u.getHost();
        String p = u.getPath() == null ? "" : u.getPath();
        return (h.endsWith("google.com") && p.startsWith("/maps")) || h.equals("maps.google.com") || h.equals("maps.app.goo.gl");
    }

    /* Google Maps app if installed; else any maps app (Petal Maps on Huawei) through a geo: link; else the browser. */
    private void openMaps(Uri u, Intent web) {
        Intent g = new Intent(Intent.ACTION_VIEW, u).setPackage("com.google.android.apps.maps");
        try { startActivity(g); return; } catch (ActivityNotFoundException ignored) { }
        String q = null;
        try { q = u.getQueryParameter("query"); if (q == null) q = u.getQueryParameter("q"); } catch (Exception ignored) { }
        if (q != null && q.length() > 0) {
            String geo = q.matches("^-?\\d+(\\.\\d+)?,\\s*-?\\d+(\\.\\d+)?$")
                    ? "geo:" + q.replace(" ", "") + "?q=" + Uri.encode(q.replace(" ", ""))
                    : "geo:0,0?q=" + Uri.encode(q);
            try { startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(geo))); return; } catch (ActivityNotFoundException ignored) { }
        }
        try { startActivity(web); } catch (ActivityNotFoundException ignored) { }
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] perms, int[] res) {
        if (code == REQ_CONTACTS_PERM) {
            if (hasContacts()) sendContacts();
            else web.evaluateJavascript("window.tkContactsNo&&window.tkContactsNo()", null);
            return;
        }
        if (code == REQ_LOC && geoCb != null) {
            geoCb.invoke(geoOrigin, hasLocation(), false);
            geoCb = null;
        }
    }

    @Override
    protected void onActivityResult(int code, int result, Intent data) {
        if (code == REQ_CONTACT) {
            if (result != RESULT_OK || data == null || data.getData() == null) return;
            try (Cursor c = getContentResolver().query(data.getData(), new String[]{
                    ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME, ContactsContract.CommonDataKinds.Phone.NUMBER}, null, null, null)) {
                if (c != null && c.moveToFirst()) {
                    JSONObject o = new JSONObject();
                    o.put("name", c.getString(0) == null ? "" : c.getString(0));
                    o.put("tel", c.getString(1) == null ? "" : c.getString(1));
                    web.evaluateJavascript("window.tkContact&&window.tkContact(" + o.toString() + ")", null);
                }
            } catch (Exception ignored) { }
            return;
        }
        if (code == REQ_CAM) {
            if (fileCb == null) return;
            if (result == RESULT_OK && camUri != null) fileCb.onReceiveValue(new Uri[]{camUri});
            else {
                if (camUri != null) try { getContentResolver().delete(camUri, null, null); } catch (Exception ignored) { }
                fileCb.onReceiveValue(null);
            }
            fileCb = null; camUri = null;
            return;
        }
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

    // Back key: previous screen inside the app; on the home screen the app asks «تبي تطلع من Trekker؟» (TK_BACK in index.html).
    private void handleBack() {
        if (gate != null && gate.blocking()) { finish(); return; }
        // Let the app close its sheet / place page / tab first; leave the app only when it has nothing left to close.
        web.evaluateJavascript("(window.TK_BACK&&window.TK_BACK())?'1':'0'", v -> {
            if ("\"1\"".equals(v)) return;
            if (web.canGoBack()) web.goBack();
            else finish();
        });
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        web.saveState(out);
    }
}
