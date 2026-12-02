package app.gotrekker.links;

import android.app.Activity;
import android.graphics.Color;
import android.os.Bundle;
import android.view.Gravity;
import android.webkit.CookieManager;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

/**
 * Ahmed signs in to Instagram HIMSELF on Instagram's own page, inside this app. The sign-in stays in this app's
 * browser storage on his phone only (nothing is sent to Trekker), so the hidden browser can open reels signed in.
 */
public class IgLoginActivity extends Activity {
    @Override protected void onCreate(Bundle s) {
        super.onCreate(s);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.BLACK);
        LinearLayout bar = new LinearLayout(this);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setPadding(24, 18, 24, 18);
        final TextView t = new TextView(this);
        t.setText("سجّل دخولك بانستغرام، وبعدين اضغط «خلصت»");
        t.setTextColor(0xFFE8D9A8);
        t.setTextSize(13);
        bar.addView(t, new LinearLayout.LayoutParams(0, -2, 1));
        Button done = new Button(this);
        done.setText("✓ خلصت");
        done.setOnClickListener(v -> finish());
        bar.addView(done);
        root.addView(bar);
        WebView w = new WebView(this);
        WebSettings ws = w.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        ws.setUserAgentString(IgWeb.UA);
        CookieManager.getInstance().setAcceptCookie(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(w, true);
        w.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                String sc = r.getUrl().getScheme(), h = r.getUrl().getHost();
                if (!"https".equals(sc) && !"http".equals(sc)) {
                    // Instagram tries to hand over to its app (intent://…) after signing in: stay here instead
                    CookieManager.getInstance().flush();
                    if (signedIn()) { t.setText("✓ دخلت. اضغط «خلصت»"); }
                    v.loadUrl("https://www.instagram.com/");
                    return true;
                }
                return h == null || !(h.endsWith("instagram.com") || h.endsWith("facebook.com"));
            }
            @Override public void onPageFinished(WebView v, String url) {
                if (signedIn()) t.setText("✓ دخلت. اضغط «خلصت»");
            }
        });
        root.addView(w, new LinearLayout.LayoutParams(-1, 0, 1));
        setContentView(root);
        w.loadUrl("https://www.instagram.com/accounts/login/");
    }

    @Override protected void onPause() { super.onPause(); CookieManager.getInstance().flush(); }

    static boolean signedIn() {
        String c = CookieManager.getInstance().getCookie("https://www.instagram.com/");
        return c != null && c.contains("sessionid=");
    }

    static void signOut() {
        CookieManager cm = CookieManager.getInstance();
        String c = cm.getCookie("https://www.instagram.com/");
        if (c != null) for (String part : c.split(";")) {
            String name = part.split("=")[0].trim();
            if (!name.isEmpty()) cm.setCookie("https://www.instagram.com/", name + "=; Max-Age=0; Domain=.instagram.com; Path=/");
        }
        cm.flush();
    }
}
