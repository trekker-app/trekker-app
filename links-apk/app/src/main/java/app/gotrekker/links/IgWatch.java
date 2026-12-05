package app.gotrekker.links;

import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.ContentUris;
import android.content.Context;
import android.content.SharedPreferences;
import android.database.Cursor;
import android.net.Uri;
import android.os.Build;
import android.provider.MediaStore;

import org.json.JSONObject;

import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/**
 * Ahmed 2026-12-05 («التطبيق يرسلها تلقائي»): when he taps Download in Instagram, the saved video/picture is sent
 * by itself. Android wakes this job whenever the phone's media library changes (no notification, no app open);
 * it takes only new files in an «Instagram» folder, skips ones already sent (same content), and uploads them like a share.
 */
public class IgWatch extends JobService {
    static final int JOB = 41;
    static SharedPreferences p(Context c) { return c.getApplicationContext().getSharedPreferences("igwatch", Context.MODE_PRIVATE); }
    static boolean on(Context c) { return p(c).getBoolean("on", false); }

    static void setKey(Context c, String k) { if (k != null && !k.isEmpty()) p(c).edit().putString("k", k).apply(); }

    static void enable(Context c, boolean v) {
        SharedPreferences.Editor e = p(c).edit().putBoolean("on", v);
        if (v) e.putLong("last", System.currentTimeMillis() / 1000); // only downloads from now on
        e.apply();
        if (v) { if (!schedule(c)) { p(c).edit().putBoolean("on", false).apply(); Fetcher.toast(c, "ما قدرت أشغّل الإرسال التلقائي على هالتلفون"); } } else try { JobScheduler js = c.getSystemService(JobScheduler.class); if (js != null) js.cancel(JOB); } catch (Throwable ignored) { }
    }

    static boolean schedule(Context c) {
        if (Build.VERSION.SDK_INT < 24 || !on(c)) return false;
        JobInfo.Builder b = new JobInfo.Builder(JOB, new ComponentName(c, IgWatch.class))
                .addTriggerContentUri(new JobInfo.TriggerContentUri(MediaStore.Video.Media.EXTERNAL_CONTENT_URI, JobInfo.TriggerContentUri.FLAG_NOTIFY_FOR_DESCENDANTS))
                .addTriggerContentUri(new JobInfo.TriggerContentUri(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, JobInfo.TriggerContentUri.FLAG_NOTIFY_FOR_DESCENDANTS))
                .setTriggerContentUpdateDelay(4000).setTriggerContentMaxDelay(20000);
        /* never crash the app over the background job (Android 14 refused the network condition without a permission) */
        try { JobScheduler js = c.getSystemService(JobScheduler.class); return js != null && js.schedule(b.build()) == JobScheduler.RESULT_SUCCESS; } catch (Throwable e) { return false; }
    }

    @Override public boolean onStartJob(JobParameters params) {
        new Thread(() -> {
            try { run(getApplicationContext()); } catch (Throwable ignored) { }
            schedule(getApplicationContext());       // content triggers fire once: listen again
            jobFinished(params, false);
        }).start();
        return true;
    }

    @Override public boolean onStopJob(JobParameters params) { schedule(getApplicationContext()); return false; }

    static final class Item { Uri uri; long added; boolean video; }

    static void run(Context c) throws Exception {
        String k = p(c).getString("k", null);
        if (!on(c) || k == null) return;
        long last = p(c).getLong("last", System.currentTimeMillis() / 1000);
        List<Item> items = new ArrayList<>();
        find(c, MediaStore.Video.Media.EXTERNAL_CONTENT_URI, true, last, items);
        find(c, MediaStore.Images.Media.EXTERNAL_CONTENT_URI, false, last, items);
        Collections.sort(items, (a, b) -> Long.compare(a.added, b.added));
        String hex = k.toLowerCase().replaceAll("[^0-9a-f]", "");
        int n = 0;
        for (Item it : items) {
            if (n >= 10) break;
            p(c).edit().putLong("last", Math.max(p(c).getLong("last", 0), it.added)).apply();
            String h = Dedup.hash(c, it.uri);
            if (h == null || Dedup.seen(c, h)) continue;
            JSONObject body = new JSONObject().put("k", k).put("u", JSONObject.NULL).put("c", JSONObject.NULL)
                    .put("n", it.video ? "Instagram download (sent automatically)" : "Instagram picture (sent automatically)");
            JSONObject r = new JSONObject(rpc("tk_link_add2", body.toString()));
            long id = r.getLong("id");
            Fetcher.toast(c, it.video ? "📥 انستا: لقيت فيديو جديد، أرسله…" : "📥 انستا: لقيت صورة جديدة، أرسلها…");
            CountDownLatch done = new CountDownLatch(1);
            List<Uri> one = new ArrayList<>(); one.add(it.uri);
            Fetcher.start(c, id, hex, null, one, done::countDown);
            done.await(4, TimeUnit.MINUTES);
            n++;
        }
    }

    static void find(Context c, Uri base, boolean video, long last, List<Item> out) {
        List<String> cols = new ArrayList<>();
        cols.add(MediaStore.MediaColumns._ID); cols.add(MediaStore.MediaColumns.DATE_ADDED);
        String where;
        String[] args;
        if (Build.VERSION.SDK_INT >= 29) {
            where = MediaStore.MediaColumns.DATE_ADDED + ">? AND " + MediaStore.MediaColumns.IS_PENDING + "=0 AND (" +
                    MediaStore.MediaColumns.RELATIVE_PATH + " LIKE ? OR " + MediaStore.MediaColumns.BUCKET_DISPLAY_NAME + " LIKE ?)";
            args = new String[]{String.valueOf(last), "%Instagram%", "%Instagram%"};
        } else {
            where = MediaStore.MediaColumns.DATE_ADDED + ">? AND " + MediaStore.MediaColumns.DATA + " LIKE ?";
            args = new String[]{String.valueOf(last), "%/Instagram/%"};
        }
        try (Cursor cur = c.getContentResolver().query(base, cols.toArray(new String[0]), where, args, MediaStore.MediaColumns.DATE_ADDED + " ASC")) {
            if (cur == null) return;
            while (cur.moveToNext()) {
                Item it = new Item();
                it.uri = ContentUris.withAppendedId(base, cur.getLong(0));
                it.added = cur.getLong(1);
                it.video = video;
                out.add(it);
            }
        } catch (Exception ignored) { }
    }

    static String rpc(String fn, String json) throws Exception {
        HttpURLConnection h = (HttpURLConnection) new URL(Fetcher.SB + "/rest/v1/rpc/" + fn).openConnection();
        h.setRequestMethod("POST"); h.setDoOutput(true);
        h.setRequestProperty("apikey", Fetcher.PK);
        h.setRequestProperty("Content-Type", "application/json");
        h.setConnectTimeout(15000); h.setReadTimeout(20000);
        try (OutputStream o = h.getOutputStream()) { o.write(json.getBytes(StandardCharsets.UTF_8)); }
        int code = h.getResponseCode();
        String t = new String(Fetcher.readAll(code >= 400 ? h.getErrorStream() : h.getInputStream()), StandardCharsets.UTF_8);
        if (code >= 400) throw new Exception("rpc " + code);
        return t;
    }
}
