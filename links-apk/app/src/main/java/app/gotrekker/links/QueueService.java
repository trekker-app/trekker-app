package app.gotrekker.links;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.IBinder;
import android.os.PowerManager;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Random;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/**
 * Downloads the waiting Instagram reels in the background (screen may be off), at a human pace
 * (Ahmed: «حتى لو ألف ريلز خلها بشرية»): one reel at a time, 40–110 s random pauses, a 4–8 min break
 * every 8–12 reels, at most 60 per hour and 300 per day. A small notification shows progress and has «وقّف».
 */
public class QueueService extends Service {
    static final String CH = "queue";
    static volatile String status = "";
    static volatile boolean running = false;
    private volatile boolean stop = false;
    private Thread worker;
    private PowerManager.WakeLock lock;

    @Override public IBinder onBind(Intent i) { return null; }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent != null && "stop".equals(intent.getAction())) { stop = true; status = "يوقف…"; note(status); return START_NOT_STICKY; }
        if (running) return START_NOT_STICKY;
        final String key = intent == null ? null : intent.getStringExtra("key");
        if (key == null) { stopSelf(); return START_NOT_STICKY; }
        running = true; stop = false; status = "يبدأ…";
        NotificationManager nm = getSystemService(NotificationManager.class);
        if (Build.VERSION.SDK_INT >= 26 && nm.getNotificationChannel(CH) == null)
            nm.createNotificationChannel(new NotificationChannel(CH, "تنزيل الريلز", NotificationManager.IMPORTANCE_LOW));
        if (Build.VERSION.SDK_INT >= 29) startForeground(7, build(status), ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
        else startForeground(7, build(status));
        PowerManager pm = (PowerManager) getSystemService(POWER_SERVICE);
        lock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "trekker:queue");
        lock.acquire(6 * 60 * 60 * 1000L);
        worker = new Thread(() -> { try { run(key); } catch (Exception ignored) { } finally { finish(); } });
        worker.start();
        return START_NOT_STICKY;
    }

    private void run(String rawKey) throws Exception {
        String folder = rawKey.toLowerCase().replaceAll("[^0-9a-f]", "");
        JSONObject body = new JSONObject(); body.put("k", rawKey); body.put("only_new", true);
        JSONArray rows = new JSONArray(post("tk_link_list", body));
        List<JSONObject> todo = new ArrayList<>();
        for (int i = rows.length() - 1; i >= 0; i--) { // oldest first
            JSONObject r = rows.getJSONObject(i);
            String u = r.optString("url", "");
            if (u.contains("instagram.com") && !"ok".equals(r.optString("media_st"))) todo.add(r);
        }
        Random rnd = new Random();
        int done = 0, nextBreak = 8 + rnd.nextInt(5);
        for (JSONObject r : todo) {
            if (stop) break;
            while (!IgPace.free(this) && !stop) { say("ينطر شوي مثل الإنسان (" + done + "/" + todo.size() + ")"); Thread.sleep(15000); }
            if (stop) break;
            say("ينزّل ريل " + (done + 1) + " من " + todo.size());
            IgPace.mark(this);
            CountDownLatch l = new CountDownLatch(1);
            Fetcher.start(this, r.getLong("id"), folder, r.getString("url"), null, l::countDown);
            l.await(150, TimeUnit.SECONDS);
            done++;
            if (done >= todo.size() || stop) break;
            boolean brk = done % nextBreak == 0;
            long wait = brk ? 240 + rnd.nextInt(241) : 40 + rnd.nextInt(71);
            if (brk) nextBreak = 8 + rnd.nextInt(5);
            long end = System.currentTimeMillis() + wait * 1000;
            while (System.currentTimeMillis() < end && !stop) {
                say("استراحة " + ((end - System.currentTimeMillis()) / 1000 + 1) + " ثانية (" + done + "/" + todo.size() + ")");
                Thread.sleep(5000);
            }
        }
        status = stop ? "وقف (" + done + "/" + todo.size() + ")" : "✓ خلص (" + done + " ريل)";
    }

    private void finish() {
        running = false;
        try { if (lock != null && lock.isHeld()) lock.release(); } catch (Exception ignored) { }
        if (Build.VERSION.SDK_INT >= 24) stopForeground(STOP_FOREGROUND_REMOVE); else stopForeground(true);
        Fetcher.toast(this, "Trekker Links: " + status);
        stopSelf();
    }

    private void say(String s) { status = s; note(s); }

    private void note(String s) {
        try { getSystemService(NotificationManager.class).notify(7, build(s)); } catch (Exception ignored) { }
    }

    private Notification build(String text) {
        int fl = Build.VERSION.SDK_INT >= 23 ? PendingIntent.FLAG_IMMUTABLE : 0;
        PendingIntent open = PendingIntent.getActivity(this, 0, new Intent(this, MainActivity.class), fl);
        PendingIntent stopI = PendingIntent.getService(this, 1, new Intent(this, QueueService.class).setAction("stop"), fl);
        Notification.Builder b = Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(this, CH) : new Notification.Builder(this);
        return b.setSmallIcon(android.R.drawable.stat_sys_download).setContentTitle("Trekker Links ينزّل الريلز")
                .setContentText(text).setOngoing(true).setOnlyAlertOnce(true).setContentIntent(open)
                .addAction(new Notification.Action.Builder(null, "وقّف", stopI).build()).build();
    }

    static String post(String fn, JSONObject body) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(Fetcher.SB + "/rest/v1/rpc/" + fn).openConnection();
        c.setRequestMethod("POST"); c.setDoOutput(true);
        c.setRequestProperty("apikey", Fetcher.PK);
        c.setRequestProperty("Content-Type", "application/json");
        c.setConnectTimeout(15000); c.setReadTimeout(30000);
        try (OutputStream o = c.getOutputStream()) { o.write(body.toString().getBytes(StandardCharsets.UTF_8)); }
        if (c.getResponseCode() >= 300) throw new Exception("rpc " + c.getResponseCode());
        return new String(Fetcher.readAll(c.getInputStream()), StandardCharsets.UTF_8);
    }
}
