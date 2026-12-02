package app.gotrekker.links;

import android.app.Activity;
import android.content.Context;
import android.os.Handler;
import android.os.Looper;
import android.view.ViewGroup;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;

import org.json.JSONArray;

import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/**
 * Instagram no longer gives the video to a plain download request, so this opens the reel in a tiny hidden
 * browser inside the app (logged out, like opening it in Chrome), lets it play for a few seconds and collects
 * the video addresses the page uses. Ahmed's own Instagram account is never used.
 */
final class IgWeb {
    static final String UA = "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36";

    /** {captions..., then video URLs}: returns [caption or null, list of candidate video URLs]. Call from a background thread. */
    static Object[] find(Context ctx, String shortcode, long waitMs) {
        final Set<String> vids = new LinkedHashSet<>();
        final String[] cap = {null};
        final String[] diag = {"no page"};
        final CountDownLatch done = new CountDownLatch(1);
        final Handler h = new Handler(Looper.getMainLooper());
        final WebView[] holder = {null};
        final String[] pages = {
                "https://www.instagram.com/reel/" + shortcode + "/",
                "https://www.instagram.com/reel/" + shortcode + "/embed/captioned/"};
        h.post(() -> {
            try {
                WebView w = new WebView(ctx);
                holder[0] = w;
                WebSettings s = w.getSettings();
                s.setJavaScriptEnabled(true);
                s.setDomStorageEnabled(true);
                s.setMediaPlaybackRequiresUserGesture(false);
                s.setUserAgentString(UA);
                android.webkit.CookieManager.getInstance().setAcceptCookie(true);
                android.webkit.CookieManager.getInstance().setAcceptThirdPartyCookies(w, true);
                w.setAlpha(0.01f);
                if (ctx instanceof Activity) {
                    ((Activity) ctx).addContentView(w, new FrameLayout.LayoutParams(4, 4));
                } else {
                    w.measure(1080, 1920); w.layout(0, 0, 1080, 1920);
                }
                w.setWebViewClient(new WebViewClient() {
                    @Override public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
                        String u = r.getUrl().toString();
                        if ((u.contains("fbcdn.net") || u.contains("cdninstagram.com")) && u.contains(".mp4")) {
                            synchronized (vids) { vids.add(clean(u)); }
                        }
                        return null;
                    }
                    @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                        String host = r.getUrl().getHost();
                        return host == null || !host.contains("instagram.com"); // stay on Instagram, never open other apps
                    }
                });
                w.loadUrl(pages[0]);
            } catch (Exception e) { done.countDown(); }
        });
        /* signed in (Ahmed's own sign-in in this app): ask Instagram's web API for the reel's video addresses */
        final String api = "(function(){if(window.__tka)return;window.__tka=1;window.__tkv=[];try{var a='ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_',sc='" + shortcode + "'.slice(0,11),n=0n;"
                + "for(var i=0;i<sc.length;i++)n=n*64n+BigInt(a.indexOf(sc[i]));"
                + "fetch('/api/v1/media/'+n+'/info/',{credentials:'include',headers:{'x-ig-app-id':'936619743392459'}}).then(function(r){window.__tks=r.status;return r.json()}).then(function(j){"
                + "var it=j.items&&j.items[0];if(!it)return;var vv=it.video_versions||[];vv.sort(function(x,y){return (x.width||0)-(y.width||0)});"
                + "vv.forEach(function(v){window.__tkv.push(v.url)});(it.carousel_media||[]).forEach(function(c){(c.video_versions||[]).slice(-1).forEach(function(v){window.__tkv.push(v.url)})});"
                + "window.__tkc=it.caption&&it.caption.text||'';}).catch(function(e){window.__tke=String(e).slice(0,60)})}catch(e){window.__tke='js '+String(e).slice(0,50)}})()";
        final String js = "(function(){try{var o=(window.__tkv||[]).slice();document.querySelectorAll('video').forEach(function(v){v.muted=true;try{v.play()}catch(e){}"
                + "var s=v.currentSrc||v.src;if(s&&s.indexOf('blob:')!==0)o.push(s);});"
                + "var h=document.documentElement.innerHTML,re=/\"(?:video_url|url)\\\\?\"\\s*:\\s*\\\\?\"(https:[^\"]+?\\.mp4[^\"]*?)\\\\?\"/g,m;"
                + "while((m=re.exec(h))&&o.length<12)o.push(m[1]);"
                + "var c=document.querySelector('meta[property=\"og:description\"]'),t=document.querySelector('.Caption');"
                + "return JSON.stringify({v:o,c:window.__tkc||(t&&t.innerText)||(c&&c.content)||'',d:'p='+location.pathname.slice(0,40)+' t='+document.title.slice(0,30)+' api='+(window.__tks||'-')+(window.__tke?' err='+window.__tke:'')+' vids='+document.querySelectorAll('video').length});}catch(e){return '{}'}})()";
        final long start = System.currentTimeMillis();
        final int[] page = {0};
        final Runnable[] tick = {null};
        tick[0] = () -> {
            WebView w = holder[0];
            if (w == null) { done.countDown(); return; }
            if (page[0] == 0 && IgLoginActivity.signedIn()) w.evaluateJavascript(api, null);
            w.evaluateJavascript(js, res -> {
                try {
                    String j = res == null ? "{}" : res;
                    if (j.startsWith("\"")) j = new org.json.JSONTokener(j).nextValue().toString();
                    org.json.JSONObject o = new org.json.JSONObject(j);
                    JSONArray a = o.optJSONArray("v");
                    if (a != null) synchronized (vids) { for (int i = 0; i < a.length(); i++) vids.add(clean(Fetcher.unesc(a.getString(i)))); }
                    diag[0] = o.optString("d", diag[0]);
                    String c = o.optString("c", "");
                    if (!c.isEmpty() && (cap[0] == null || c.length() > cap[0].length())) cap[0] = c;
                } catch (Exception ignored) { }
                long t = System.currentTimeMillis() - start;
                boolean have; synchronized (vids) { have = !vids.isEmpty(); }
                if (have && t > 4000) { done.countDown(); return; }
                if (t > waitMs / 2 && page[0] == 0) { page[0] = 1; w.loadUrl(pages[1]); }
                if (t > waitMs) { done.countDown(); return; }
                h.postDelayed(tick[0], 1500);
            });
        };
        h.postDelayed(tick[0], 3000);
        try { done.await(waitMs + 8000, TimeUnit.MILLISECONDS); } catch (InterruptedException ignored) { }
        h.post(() -> {
            WebView w = holder[0];
            if (w == null) return;
            try { if (w.getParent() instanceof ViewGroup) ((ViewGroup) w.getParent()).removeView(w); w.stopLoading(); w.destroy(); } catch (Exception ignored) { }
        });
        List<String> out;
        synchronized (vids) { out = new ArrayList<>(vids); }
        return new Object[]{cap[0], out, "in=" + IgLoginActivity.signedIn() + " " + diag[0] + " cands=" + out.size()};
    }

    /** the page asks for the video in small pieces (bytestart/byteend); without them the address gives the whole file */
    static String clean(String u) {
        return u.replaceAll("([?&])bytestart=\\d+&?", "$1").replaceAll("([?&])byteend=\\d+&?", "$1").replaceAll("[?&]$", "");
    }
}
