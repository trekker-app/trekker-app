package app.gotrekker.links;

import android.content.ContentResolver;
import android.content.Context;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.CookieHandler;
import java.net.CookieManager;
import java.net.CookiePolicy;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Runs on Ahmed's phone, one video at a time and only when he presses «أرسل»:
 * gets the video of a shared TikTok / Instagram link (or the files he shared from the gallery)
 * and uploads it to Trekker's private "trend-media" storage, so the Trend Scout can read every place in it.
 */
final class Fetcher {
    static final String SB = "https://qszydmpznwiccvvvqgrn.supabase.co";
    static final String PK = "sb_publishable_MuF2lTbey3rujvgbzUVhwQ_e9luMkGj";
    static final String UA = "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Mobile Safari/537.36";
    static final int MAX = 50 * 1024 * 1024;

    static void start(Context ctx, long id, String key, String url, List<Uri> files, Runnable after) {
        final Context app = ctx.getApplicationContext();
        new Thread(() -> {
            String msg;
            try {
                List<String> paths = new ArrayList<>();
                String cap = null;
                if (files != null && !files.isEmpty()) {
                    int n = 0;
                    for (Uri u : files) {
                        ContentResolver cr = app.getContentResolver();
                        String type = cr.getType(u);
                        if (type == null) type = "application/octet-stream";
                        byte[] b = readAll(cr.openInputStream(u));
                        String ext = type.startsWith("video") ? ".mp4" : type.contains("png") ? ".png" : ".jpg";
                        paths.add(upload(key, id + "-" + (++n) + ext, b, type));
                    }
                } else if (url != null && !url.isEmpty()) {
                    String[] got = videoOf(url);
                    cap = got[1];
                    if (got[0] == null) { report(key, id, paths, "fail", cap); toast(app, "انحفظ اللنك، بس ما قدرت أنزل الفيديو. لو فيه أماكن كثيرة دز سكرين شوت أو تسجيل شاشة"); if (after != null) new Handler(Looper.getMainLooper()).post(after); return; }
                    byte[] b = get(got[0], url);
                    paths.add(upload(key, id + "-1.mp4", b, "video/mp4"));
                }
                if (paths.isEmpty()) { if (after != null) new Handler(Looper.getMainLooper()).post(after); return; }
                report(key, id, paths, "ok", cap);
                msg = paths.size() == 1 ? "✓ انرفع الفيديو، الايجنت بيحلله" : "✓ انرفعت " + paths.size() + " ملفات، الايجنت بيحللها";
            } catch (Exception e) {
                try { report(key, id, new ArrayList<>(), "fail", null); } catch (Exception ignored) { }
                msg = "انحفظ اللنك، بس ما قدرت أرفع الفيديو";
            }
            toast(app, msg);
            if (after != null) new Handler(Looper.getMainLooper()).post(after);
        }).start();
    }

    /** returns {videoUrl or null, caption or null} */
    static String[] videoOf(String link) throws Exception {
        if (CookieHandler.getDefault() == null) CookieHandler.setDefault(new CookieManager(null, CookiePolicy.ACCEPT_ALL));
        String[] page = page(link);
        String finalUrl = page[0], html = page[1];
        String cap = meta(html, "og:description");
        if (cap == null) cap = meta(html, "og:title");
        String v = null;
        if (finalUrl.contains("tiktok.com")) {
            v = first(html, "\"playAddr\":\"([^\"]+)\"", "\"downloadAddr\":\"([^\"]+)\"");
            String d = first(html, "\"desc\":\"([^\"]{3,})\"");
            if (d != null) cap = unesc(d);
        } else if (finalUrl.contains("instagram.com")) {
            v = first(html, "\"video_url\":\"([^\"]+)\"", "property=\"og:video(?::secure_url)?\" content=\"([^\"]+)\"", "\"contentUrl\":\"([^\"]+)\"");
            if (v == null) {
                Matcher m = Pattern.compile("instagram\\.com/(?:[^/]+/)?(?:reel|reels|p|tv)/([A-Za-z0-9_-]+)").matcher(finalUrl);
                if (m.find()) {
                    String[] emb = page("https://www.instagram.com/reel/" + m.group(1) + "/embed/captioned/");
                    v = first(emb[1], "video_url\\\\*\"\\s*:\\s*\\\\*\"(https:[^\"]+?)\\\\*\"", "<video[^>]+src=\"([^\"]+)\"");
                    if (cap == null) {
                        String c = first(emb[1], "class=\"Caption\"[^>]*>(.*?)</div>");
                        if (c != null) cap = c.replaceAll("<[^>]+>", " ").replaceAll("\\s+", " ").trim();
                    }
                }
            }
        }
        if (cap != null) cap = html(cap);
        return new String[]{v == null ? null : unesc(v), cap};
    }

    static String[] page(String u) throws Exception {
        String cur = u;
        for (int i = 0; i < 6; i++) {
            HttpURLConnection c = (HttpURLConnection) new URL(cur).openConnection();
            c.setInstanceFollowRedirects(false);
            c.setRequestProperty("User-Agent", UA);
            c.setRequestProperty("Accept-Language", "ar,en;q=0.8");
            c.setConnectTimeout(15000); c.setReadTimeout(20000);
            int code = c.getResponseCode();
            if (code >= 300 && code < 400 && c.getHeaderField("Location") != null) {
                cur = new URL(new URL(cur), c.getHeaderField("Location")).toString(); c.disconnect(); continue;
            }
            byte[] b = readAll(code >= 400 ? c.getErrorStream() : c.getInputStream());
            return new String[]{cur, new String(b, StandardCharsets.UTF_8)};
        }
        throw new Exception("redirects");
    }

    static byte[] get(String u, String referer) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(u).openConnection();
        c.setRequestProperty("User-Agent", UA);
        c.setRequestProperty("Referer", referer.contains("tiktok") ? "https://www.tiktok.com/" : "https://www.instagram.com/");
        c.setConnectTimeout(15000); c.setReadTimeout(60000);
        if (c.getResponseCode() >= 400) throw new Exception("video " + c.getResponseCode());
        return readAll(c.getInputStream());
    }

    static String upload(String key, String name, byte[] b, String type) throws Exception {
        String path = key + "/" + name;
        HttpURLConnection c = (HttpURLConnection) new URL(SB + "/storage/v1/object/trend-media/" + path).openConnection();
        c.setRequestMethod("POST"); c.setDoOutput(true);
        c.setRequestProperty("apikey", PK);
        c.setRequestProperty("Content-Type", type);
        c.setRequestProperty("x-upsert", "true");
        c.setFixedLengthStreamingMode(b.length);
        c.setConnectTimeout(15000); c.setReadTimeout(120000);
        try (OutputStream o = c.getOutputStream()) { o.write(b); }
        int code = c.getResponseCode();
        if (code >= 300) throw new Exception("upload " + code + " " + new String(readAll(c.getErrorStream()), StandardCharsets.UTF_8));
        return path;
    }

    static void report(String key, long id, List<String> paths, String st, String cap) throws Exception {
        JSONObject j = new JSONObject();
        j.put("k", key); j.put("link_id", id); j.put("paths", new JSONArray(paths)); j.put("st", st);
        if (cap != null) j.put("cap", cap.length() > 1200 ? cap.substring(0, 1200) : cap);
        HttpURLConnection c = (HttpURLConnection) new URL(SB + "/rest/v1/rpc/tk_link_media").openConnection();
        c.setRequestMethod("POST"); c.setDoOutput(true);
        c.setRequestProperty("apikey", PK);
        c.setRequestProperty("Content-Type", "application/json");
        try (OutputStream o = c.getOutputStream()) { o.write(j.toString().getBytes(StandardCharsets.UTF_8)); }
        c.getResponseCode();
    }

    static byte[] readAll(InputStream in) throws Exception {
        if (in == null) return new byte[0];
        try (InputStream i = in) {
            ByteArrayOutputStream o = new ByteArrayOutputStream();
            byte[] buf = new byte[65536]; int r, total = 0;
            while ((r = i.read(buf)) > 0) { o.write(buf, 0, r); total += r; if (total > MAX) throw new Exception("too big"); }
            return o.toByteArray();
        }
    }

    static String first(String s, String... res) {
        if (s == null) return null;
        for (String re : res) { Matcher m = Pattern.compile(re, Pattern.DOTALL).matcher(s); if (m.find()) return m.group(1); }
        return null;
    }
    static String meta(String html, String prop) {
        return first(html, "property=\"" + prop + "\" content=\"([^\"]*)\"", "content=\"([^\"]*)\" property=\"" + prop + "\"");
    }
    static String unesc(String s) {
        s = s.replace("\\\\/", "/").replace("\\/", "/").replace("\\u0026", "&").replace("\\u002F", "/").replace("\\u002f", "/").replace("&amp;", "&");
        Matcher m = Pattern.compile("\\\\u([0-9a-fA-F]{4})").matcher(s);
        StringBuffer sb = new StringBuffer();
        while (m.find()) m.appendReplacement(sb, Matcher.quoteReplacement(String.valueOf((char) Integer.parseInt(m.group(1), 16))));
        m.appendTail(sb);
        return sb.toString();
    }
    static String html(String s) {
        Matcher m = Pattern.compile("&#(x?)([0-9a-fA-F]+);").matcher(s);
        StringBuffer sb = new StringBuffer();
        while (m.find()) {
            int cp; try { cp = Integer.parseInt(m.group(2), m.group(1).isEmpty() ? 10 : 16); } catch (Exception e) { cp = 32; }
            m.appendReplacement(sb, Matcher.quoteReplacement(new String(Character.toChars(cp))));
        }
        m.appendTail(sb); s = sb.toString();
        return s.replace("&quot;", "\"").replace("&#39;", "'").replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
                .trim();
    }
    static void toast(Context c, String m) {
        new Handler(Looper.getMainLooper()).post(() -> Toast.makeText(c, m, Toast.LENGTH_LONG).show());
    }
}
