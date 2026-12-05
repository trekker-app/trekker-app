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
                String cap = null, igDiag = null;
                if (files != null && !files.isEmpty()) {
                    int n = 0;
                    for (Uri u : files) {
                        ContentResolver cr = app.getContentResolver();
                        String type = cr.getType(u);
                        if (type == null) type = "application/octet-stream";
                        ++n;
                        if (type.startsWith("video")) {
                            List<byte[]> sh = new ArrayList<>();
                            try { sh = sheets(app, null, u); } catch (Throwable ignored) { }
                            if (!sh.isEmpty()) {
                                for (int i = 0; i < sh.size(); i++)
                                    paths.add(upload(key, id + "-" + n + "-s" + String.format(java.util.Locale.US, "%02d", i + 1) + ".jpg", sh.get(i), "image/jpeg"));
                                continue;
                            }
                            paths.addAll(putVideo(app, key, id + "-" + n, readAll(cr.openInputStream(u))));
                            continue;
                        }
                        byte[] b = readAll(cr.openInputStream(u));
                        String ext = type.contains("png") ? ".png" : ".jpg";
                        paths.add(upload(key, id + "-" + n + ext, b, type));
                    }
                } else if (url != null && !url.isEmpty()) {
                    String[] got = videoOf(url);
                    cap = got[1];
                    if (got[0] == null && url.contains("instagram.com")) {
                        /* Instagram: open the reel in a hidden browser inside the app and take the video it plays */
                        java.util.regex.Matcher m = Pattern.compile("/(?:reel|reels|p|tv)/([A-Za-z0-9_-]+)").matcher(url);
                        if (m.find()) {
                            toast(app, "انستغرام: أفتح الريل وألقط الفيديو…");
                            Object[] r = IgWeb.find(ctx, m.group(1), 24000);
                            if (cap == null && r[0] != null) cap = (String) r[0];
                            @SuppressWarnings("unchecked") List<String> cands = (List<String>) r[1];
                            String dl = "";
                            for (String v : cands) {
                                try {
                                    byte[] b = get(v, url);
                                    List<byte[]> sh = sheets(app, b, null);
                                    if (sh.isEmpty()) continue; // a sound-only piece: try the next one
                                    for (int i = 0; i < sh.size(); i++)
                                        paths.add(upload(key, id + "-1-s" + String.format(java.util.Locale.US, "%02d", i + 1) + ".jpg", sh.get(i), "image/jpeg"));
                                    break;
                                } catch (Throwable e) { dl = " dl=" + String.valueOf(e.getMessage()).replaceAll("https?://\\S+", "url"); if (dl.length() > 80) dl = dl.substring(0, 80); }
                            }
                            igDiag = "[ig " + r[2] + dl + "]";
                            if (!paths.isEmpty()) {
                                report(key, id, paths, "ok", cap);
                                toast(app, "✓ انرفع، الايجنت بيحلله بأقرب تشغيلة");
                                if (after != null) new Handler(Looper.getMainLooper()).post(after);
                                return;
                            }
                        }
                    }
                    if (got[0] == null && got.length > 2 && got[2] != null) {
                        /* Ahmed 2026-12-05 «اذا الفيديو صور؟»: TikTok photo post → upload every picture */
                        int n = 0, tried = 0; String err = "";
                        for (String iu : got[2].split("\n")) {
                            if (iu.trim().isEmpty()) continue;
                            tried++;
                            try { paths.add(upload(key, id + "-p" + String.format(java.util.Locale.US, "%02d", ++n) + ".jpg", toJpeg(get(unesc(iu.trim()), url)), "image/jpeg")); }
                            catch (Throwable e) { err = String.valueOf(e.getMessage()).replaceAll("https?://\\S+", "url"); if (err.length() > 60) err = err.substring(0, 60); }
                        }
                        igDiag = "[tt photo imgs=" + tried + " up=" + paths.size() + (err.isEmpty() ? "" : " e=" + err) + "]";
                        if (!paths.isEmpty()) {
                            report(key, id, paths, "ok", paths.size() < tried ? (cap == null ? "" : cap + " ") + igDiag : cap);
                            toast(app, "✓ انرفعت " + paths.size() + " صورة، الايجنت بيحللها بأقرب تشغيلة");
                            if (after != null) new Handler(Looper.getMainLooper()).post(after);
                            return;
                        }
                    }
                    if (got[0] == null) { report(key, id, paths, "fail", igDiag == null ? cap : (cap == null ? "" : cap + " ") + igDiag); toast(app, url.contains("instagram") ? "انحفظ اللنك، بس انستغرام ما عطاني الفيديو. نزّله من ⋯ ← تنزيل وشاركه هني" : got.length > 2 && got[2] != null ? "انحفظ اللنك، بس تيك توك ما عطاني الصور. احفظ الصور (⋯ ← حفظ) وشاركها هني من الاستوديو" : "انحفظ اللنك، بس ما قدرت أنزل الفيديو. لو فيه أماكن كثيرة دز سكرين شوت أو تسجيل شاشة"); if (after != null) new Handler(Looper.getMainLooper()).post(after); return; }
                    byte[] b = get(got[0], url);
                    paths.addAll(putVideo(app, key, id + "-1", b));
                }
                if (paths.isEmpty()) { if (after != null) new Handler(Looper.getMainLooper()).post(after); return; }
                report(key, id, paths, "ok", cap);
                if (files != null) for (Uri u : files) Dedup.mark(app, Dedup.hash(app, u)); // same video won't be sent twice
                msg = "✓ انرفع، الايجنت بيحلله بأقرب تشغيلة";
            } catch (Exception e) {
                try { report(key, id, new ArrayList<>(), "fail", null); } catch (Exception ignored) { }
                msg = "انحفظ اللنك، بس ما قدرت أرفع الفيديو";
            }
            toast(app, msg);
            if (after != null) new Handler(Looper.getMainLooper()).post(after);
        }).start();
    }


    /** TikTok offers the same video in several qualities: take the smallest (the scout only needs to read it). */
    static String smallestTikTok(String html) {
        try {
            String js = first(html, "<script id=\"__UNIVERSAL_DATA_FOR_REHYDRATION__\"[^>]*>(.*?)</script>");
            if (js == null) return null;
            JSONObject video = new JSONObject(js).getJSONObject("__DEFAULT_SCOPE__").getJSONObject("webapp.video-detail")
                    .getJSONObject("itemInfo").getJSONObject("itemStruct").getJSONObject("video");
            JSONArray br = video.optJSONArray("bitrateInfo");
            String best = null; long min = Long.MAX_VALUE;
            if (br != null) for (int i = 0; i < br.length(); i++) {
                JSONObject o = br.getJSONObject(i);
                long rate = o.optLong("Bitrate", Long.MAX_VALUE);
                JSONObject pa = o.optJSONObject("PlayAddr");
                JSONArray ul = pa == null ? null : pa.optJSONArray("UrlList");
                if (ul != null && ul.length() > 0 && rate < min) { min = rate; best = ul.getString(ul.length() - 1); }
            }
            if (best == null) best = video.optString("playAddr", null);
            return best;
        } catch (Exception e) { return null; }
    }

    /** Uploads small picture sheets (9 frames each) instead of the whole video; the video itself only if that fails. */
    static List<String> putVideo(Context app, String key, String base, byte[] video) throws Exception {
        List<String> out = new ArrayList<>();
        try {
            List<byte[]> sheets = sheets(app, video, null);
            if (!sheets.isEmpty()) {
                for (int i = 0; i < sheets.size(); i++)
                    out.add(upload(key, base + "-s" + String.format(java.util.Locale.US, "%02d", i + 1) + ".jpg", sheets.get(i), "image/jpeg"));
                return out;
            }
        } catch (Throwable ignored) { out.clear(); }
        out.add(upload(key, base + ".mp4", video, "video/mp4"));
        return out;
    }

    /** one frame every 2 s (3 s for long videos, at most 90), 3×3 per sheet, 1080 px wide JPEG */
    static List<byte[]> sheets(Context app, byte[] video, Uri uri) throws Exception {
        java.io.File f = java.io.File.createTempFile("tk", ".mp4", app.getCacheDir());
        List<byte[]> out = new ArrayList<>();
        android.media.MediaMetadataRetriever r = new android.media.MediaMetadataRetriever();
        try {
            if (uri != null) r.setDataSource(app, uri);
            else {
                try (java.io.FileOutputStream o = new java.io.FileOutputStream(f)) { o.write(video); }
                r.setDataSource(f.getAbsolutePath());
            }
            String ds = r.extractMetadata(android.media.MediaMetadataRetriever.METADATA_KEY_DURATION);
            long dur = ds == null ? 180000 : Long.parseLong(ds);
            long step = dur > 180000 ? 3000 : 2000;
            List<android.graphics.Bitmap> frames = new ArrayList<>();
            for (long t = 500; t < dur && frames.size() < 90; t += step) {
                android.graphics.Bitmap b = android.os.Build.VERSION.SDK_INT >= 27
                        ? r.getScaledFrameAtTime(t * 1000, android.media.MediaMetadataRetriever.OPTION_CLOSEST_SYNC, 360, 640)
                        : r.getFrameAtTime(t * 1000, android.media.MediaMetadataRetriever.OPTION_CLOSEST_SYNC);
                if (b == null) { if (ds == null) break; continue; }
                int w = 360, h = Math.max(1, Math.round(b.getHeight() * (360f / b.getWidth())));
                frames.add(android.graphics.Bitmap.createScaledBitmap(b, w, h, true));
                b.recycle();
            }
            for (int i = 0; i < frames.size(); i += 9) {
                List<android.graphics.Bitmap> part = frames.subList(i, Math.min(i + 9, frames.size()));
                int cw = 360, ch = 0;
                for (android.graphics.Bitmap b : part) ch = Math.max(ch, b.getHeight());
                int rows = (part.size() + 2) / 3;
                android.graphics.Bitmap sheet = android.graphics.Bitmap.createBitmap(cw * 3, ch * rows, android.graphics.Bitmap.Config.RGB_565);
                android.graphics.Canvas c = new android.graphics.Canvas(sheet);
                c.drawColor(android.graphics.Color.BLACK);
                for (int k = 0; k < part.size(); k++) c.drawBitmap(part.get(k), (k % 3) * cw, (k / 3) * ch, null);
                ByteArrayOutputStream o = new ByteArrayOutputStream();
                sheet.compress(android.graphics.Bitmap.CompressFormat.JPEG, 72, o);
                sheet.recycle();
                out.add(o.toByteArray());
            }
            for (android.graphics.Bitmap b : frames) b.recycle();
        } finally {
            try { r.release(); } catch (Exception ignored) { }
            //noinspection ResultOfMethodCallIgnored
            f.delete();
        }
        return out;
    }

    /** TikTok search suggestions + on-video text stickers, e.g. "TikTok search: X, Y | On-video text: Z" (null if none). */
    static String tikTokWords(String html) {
        try {
            java.util.LinkedHashSet<String> sw = new java.util.LinkedHashSet<>(), st = new java.util.LinkedHashSet<>();
            Matcher m = Pattern.compile("\"suggestedWords\":\\[(.*?)\\]").matcher(html);
            while (m.find()) { Matcher w = Pattern.compile("\"((?:[^\"\\\\]|\\\\.)+)\"").matcher(m.group(1)); while (w.find()) sw.add(unesc(w.group(1)).trim()); }
            int vs = html.indexOf("videoSuggestWordsList");
            m = Pattern.compile("\"word\":\"((?:[^\"\\\\]|\\\\.)+)\"").matcher(vs < 0 ? "" : html.substring(vs, Math.min(html.length(), vs + 4000)));
            while (m.find()) sw.add(unesc(m.group(1)).trim());
            m = Pattern.compile("\"stickerText\":\\[(.*?)\\]").matcher(html);
            while (m.find()) { Matcher w = Pattern.compile("\"((?:[^\"\\\\]|\\\\.)+)\"").matcher(m.group(1)); while (w.find()) st.add(unesc(w.group(1)).trim()); }
            sw.remove(""); st.remove("");
            StringBuilder b = new StringBuilder();
            if (!sw.isEmpty()) b.append("TikTok search: ").append(String.join(", ", sw));
            if (!st.isEmpty()) b.append(b.length() > 0 ? " | " : "").append("On-video text: ").append(String.join(" / ", st));
            return b.length() == 0 ? null : (b.length() > 500 ? b.substring(0, 500) : b.toString());
        } catch (Exception e) { return null; }
    }

    /** returns {videoUrl or null, caption or null} */
    static String[] videoOf(String link) throws Exception {
        if (CookieHandler.getDefault() == null) CookieHandler.setDefault(new CookieManager(null, CookiePolicy.ACCEPT_ALL));
        String[] page = page(link);
        String finalUrl = page[0], html = page[1];
        String cap = meta(html, "og:description");
        if (cap == null) cap = meta(html, "og:title");
        String v = null;
        String imgs = null, tdiag = null;
        if (finalUrl.contains("tiktok.com")) {
            imgs = tikTokImages(html);
            if (imgs == null) imgs = imagesRx(html);
            if (imgs == null) {
                v = smallestTikTok(html);
                if (v == null) v = first(html, "\"playAddr\":\"([^\"]+)\"", "\"downloadAddr\":\"([^\"]+)\"");
            }
            if (imgs == null && v == null) {
                /* no data in the page (photo posts often come like this): ask TikTok's item API, then take the cover picture */
                String pid = first(finalUrl, "/(?:photo|video|v)/(\\d+)");
                String how = "none";
                if (pid != null) try { String api = page("https://www.tiktok.com/api/item/detail/?itemId=" + pid + "&aid=1988")[1]; imgs = imagesRx(api); if (imgs != null) how = "api"; else { v = first(api, "\"playAddr\":\"([^\"]+)\""); if (v != null) how = "api-video"; } } catch (Exception ignored) { }
                if (imgs == null && v == null) { String og = meta(html, "og:image"); if (og != null) { imgs = og + "\n"; how = "cover"; } }
                if (imgs == null && v == null && pid != null) try {
                    String oe = page("https://www.tiktok.com/oembed?url=" + java.net.URLEncoder.encode(finalUrl, "UTF-8"))[1];
                    String th = first(oe, "\"thumbnail_url\":\"([^\"]+)\"");
                    if (th != null) { imgs = th + "\n"; how = "oembed"; }
                } catch (Exception ignored) { }
                String shape = finalUrl.replaceAll("https?://([^/?]+)", "$1").replaceAll("\\d{6,}", "N").replaceAll("\\?.*", "");
                tdiag = "[tt " + how + " page=" + (html == null ? 0 : html.length() / 1024) + "k " + (shape.length() > 60 ? shape.substring(0, 60) : shape) + "]";
                if (imgs == null && v == null) imgs = "";
            }
            String d = first(html, "\"desc\":\"([^\"]{3,})\"");
            if (d != null) cap = unesc(d);
            /* Ahmed 2026-12-05: creators hide the place name in TikTok's «search» suggestion (🔍 under the video / above the
               comments) or in text stickers on the video: send those words too so the analysis can read them. */
            /* the same video comes with different short links: send TikTok's own id so the analysis can spot repeats */
            String tid = first(finalUrl, "/(?:video|photo|v)/(\\d{8,})");
            if (tid != null) cap = (cap == null ? "" : cap + " | ") + "TikTok id: " + tid;
            String extra = tikTokWords(html);
            if (extra != null) cap = (cap == null ? "" : cap + " | ") + extra;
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
        if (tdiag != null) cap = (cap == null ? "" : cap + " ") + tdiag;
        return new String[]{v == null ? null : unesc(v), cap, imgs};
    }

    /** TikTok photo posts (slideshows): the picture links, one per line (null if the post is a normal video). */
    static String tikTokImages(String html) {
        try {
            String js = first(html, "<script id=\"__UNIVERSAL_DATA_FOR_REHYDRATION__\"[^>]*>(.*?)</script>");
            if (js == null) return null;
            JSONObject it = new JSONObject(js).getJSONObject("__DEFAULT_SCOPE__").getJSONObject("webapp.video-detail")
                    .getJSONObject("itemInfo").getJSONObject("itemStruct");
            JSONObject ip = it.optJSONObject("imagePost");
            JSONArray im = ip == null ? null : ip.optJSONArray("images");
            if (im == null || im.length() == 0) return null;
            StringBuilder b = new StringBuilder();
            for (int i = 0; i < im.length() && i < 35; i++) {
                JSONObject u = im.getJSONObject(i).optJSONObject("imageURL");
                JSONArray ul = u == null ? null : u.optJSONArray("urlList");
                if (ul != null && ul.length() > 0) b.append(ul.getString(0)).append('\n');
            }
            return b.length() == 0 ? null : b.toString();
        } catch (Exception e) { return null; }
    }

    /** picture links of a photo post found anywhere in a page / API answer (first link of each urlList after "imagePost") */
    static String imagesRx(String txt) {
        if (txt == null) return null;
        int at = txt.indexOf("\"imagePost\"");
        if (at < 0) return null;
        String seg = txt.substring(at, Math.min(txt.length(), at + 120000));
        Matcher m = Pattern.compile("\"imageURL\":\\{\"urlList\":\\[\"((?:[^\"\\\\]|\\\\.)+)\"").matcher(seg);
        StringBuilder b = new StringBuilder(); int n = 0;
        while (m.find() && n < 35) { b.append(m.group(1)).append('\n'); n++; }
        return b.length() == 0 ? null : b.toString();
    }

    /** any picture (jpeg/png/webp/heic) → JPEG, at most 1080 px wide, so the analysis can read it */
    static byte[] toJpeg(byte[] in) {
        try {
            android.graphics.Bitmap bm = android.graphics.BitmapFactory.decodeByteArray(in, 0, in.length);
            if (bm == null) return in;
            if (bm.getWidth() > 1080) bm = android.graphics.Bitmap.createScaledBitmap(bm, 1080, bm.getHeight() * 1080 / bm.getWidth(), true);
            java.io.ByteArrayOutputStream o = new java.io.ByteArrayOutputStream();
            bm.compress(android.graphics.Bitmap.CompressFormat.JPEG, 85, o);
            return o.toByteArray();
        } catch (Throwable e) { return in; }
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
