package app.gotrekker.links;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.ClipData;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.net.Uri;
import android.os.Build;
import android.os.IBinder;

import java.util.ArrayList;
import java.util.List;

/**
 * Uploads a shared video in the background (Ahmed: the share card should close at once, «خشه ورا»).
 * A small notification «يرفع…» stays until the upload ends; Android would stop a plain background thread.
 */
public class UploadService extends Service {
    static final String CH = "upload";
    private int jobs = 0;

    @Override public IBinder onBind(Intent i) { return null; }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent == null) { if (jobs == 0) stopSelf(); return START_NOT_STICKY; }
        NotificationManager nm = getSystemService(NotificationManager.class);
        if (Build.VERSION.SDK_INT >= 26 && nm.getNotificationChannel(CH) == null)
            nm.createNotificationChannel(new NotificationChannel(CH, "رفع الفيديوهات", NotificationManager.IMPORTANCE_LOW));
        jobs++;
        Notification n = build(jobs > 1 ? "يرفع " + jobs + " فيديو…" : "يرفع الفيديو…");
        if (Build.VERSION.SDK_INT >= 29) startForeground(8, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
        else startForeground(8, n);
        List<Uri> files = new ArrayList<>();
        ClipData cd = intent.getClipData();
        if (cd != null) for (int i = 0; i < cd.getItemCount(); i++) if (cd.getItemAt(i).getUri() != null) files.add(cd.getItemAt(i).getUri());
        Fetcher.start(this, intent.getLongExtra("id", 0), intent.getStringExtra("key"), intent.getStringExtra("url"),
                files.isEmpty() ? null : files, () -> {
                    jobs--;
                    if (jobs <= 0) {
                        if (Build.VERSION.SDK_INT >= 24) stopForeground(STOP_FOREGROUND_REMOVE); else stopForeground(true);
                        stopSelf();
                    } else note("يرفع " + jobs + " فيديو…");
                });
        return START_NOT_STICKY;
    }

    private void note(String s) { try { getSystemService(NotificationManager.class).notify(8, build(s)); } catch (Exception ignored) { } }

    private Notification build(String text) {
        int fl = Build.VERSION.SDK_INT >= 23 ? PendingIntent.FLAG_IMMUTABLE : 0;
        PendingIntent open = PendingIntent.getActivity(this, 0, new Intent(this, MainActivity.class), fl);
        Notification.Builder b = Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(this, CH) : new Notification.Builder(this);
        return b.setSmallIcon(android.R.drawable.stat_sys_upload).setContentTitle("Trekker Links")
                .setContentText(text).setOngoing(true).setOnlyAlertOnce(true).setContentIntent(open).build();
    }
}
