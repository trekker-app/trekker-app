package app.gotrekker.trekker;

import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Build;
import android.util.TypedValue;
import android.view.Gravity;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.Locale;

/**
 * Forced update: every new APK build publishes version.json next to Trekker.apk.
 * If this install is older than "min", the app is replaced by a full-screen «update» screen
 * until the user installs the new version. Offline: the last known "min" still applies.
 * Installs from Google Play are skipped here (Play gets its own in-app update at store launch).
 */
final class UpdateGate {
    static final String VERSION_URL = "https://github.com/trekker-app/trekker-app/releases/download/apk-latest/version.json";
    static final String APK_URL = "https://github.com/trekker-app/trekker-app/releases/download/apk-latest/Trekker.apk";

    private final Activity a;
    private boolean shown;

    UpdateGate(Activity a) { this.a = a; }

    private long myCode() {
        try {
            PackageInfo p = a.getPackageManager().getPackageInfo(a.getPackageName(), 0);
            return Build.VERSION.SDK_INT >= 28 ? p.getLongVersionCode() : p.versionCode;
        } catch (Exception e) { return Long.MAX_VALUE; }
    }

    private boolean fromPlay() {
        try {
            String i = Build.VERSION.SDK_INT >= 30
                    ? a.getPackageManager().getInstallSourceInfo(a.getPackageName()).getInstallingPackageName()
                    : a.getPackageManager().getInstallerPackageName(a.getPackageName());
            return "com.android.vending".equals(i);
        } catch (Exception e) { return false; }
    }

    private SharedPreferences prefs() { return a.getSharedPreferences("tk_update", Activity.MODE_PRIVATE); }

    /** Call from onCreate and onResume. Never throws, never blocks the UI thread. */
    void check() {
        try {
            // Google Play build: updates come only from Play (Play policy: no self-updates from outside the store)
            if (BuildConfig.PLAY || fromPlay()) return;
            final long mine = myCode();
            if (prefs().getLong("min", 0) > mine) { show(prefs().getString("apk", APK_URL)); }
            new Thread(() -> {
                try {
                    HttpURLConnection c = (HttpURLConnection) new URL(VERSION_URL + "?t=" + System.currentTimeMillis()).openConnection();
                    c.setConnectTimeout(8000); c.setReadTimeout(8000); c.setUseCaches(false);
                    c.setInstanceFollowRedirects(true);
                    if (c.getResponseCode() != 200) return;
                    StringBuilder sb = new StringBuilder();
                    try (BufferedReader r = new BufferedReader(new InputStreamReader(c.getInputStream(), "UTF-8"))) {
                        String l; while ((l = r.readLine()) != null) sb.append(l);
                    }
                    JSONObject j = new JSONObject(sb.toString());
                    long min = j.optLong("min", 0);
                    String apk = j.optString("apk", APK_URL);
                    if (!apk.startsWith("https://github.com/trekker-app/")) apk = APK_URL;
                    prefs().edit().putLong("min", min).putString("apk", apk).apply();
                    if (min > mine) { final String u = apk; a.runOnUiThread(() -> show(u)); }
                } catch (Throwable ignored) { }
            }).start();
        } catch (Throwable ignored) { }
    }

    private int dp(float v) { return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, a.getResources().getDisplayMetrics()); }

    private void show(final String apk) {
        if (shown || a.isFinishing()) return;
        shown = true;
        boolean ar = "ar".equals(Locale.getDefault().getLanguage());
        int gold = Color.parseColor("#D4AF37");

        LinearLayout box = new LinearLayout(a);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setGravity(Gravity.CENTER);
        box.setBackgroundColor(Color.parseColor("#0B0B0F"));
        box.setPadding(dp(32), dp(32), dp(32), dp(32));

        TextView logo = new TextView(a);
        logo.setText("Trekker");
        logo.setTextColor(gold);
        logo.setTextSize(30);
        logo.setTypeface(Typeface.DEFAULT_BOLD);
        logo.setGravity(Gravity.CENTER);
        box.addView(logo);

        TextView title = new TextView(a);
        title.setText(ar ? "فيه نسخة جديدة من Trekker" : "A new version of Trekker is here");
        title.setTextColor(Color.WHITE);
        title.setTextSize(22);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        title.setGravity(Gravity.CENTER);
        title.setPadding(0, dp(28), 0, dp(10));
        box.addView(title);

        TextView body = new TextView(a);
        body.setText(ar ? "حدّث التطبيق عشان تقدر تكمل" : "Please update the app to continue");
        body.setTextColor(Color.parseColor("#B8B8C0"));
        body.setTextSize(16);
        body.setGravity(Gravity.CENTER);
        box.addView(body);

        TextView btn = new TextView(a);
        btn.setText(ar ? "حدّث الآن" : "Update now");
        btn.setTextColor(Color.parseColor("#0B0B0F"));
        btn.setTextSize(17);
        btn.setTypeface(Typeface.DEFAULT_BOLD);
        btn.setGravity(Gravity.CENTER);
        btn.setPadding(dp(40), dp(15), dp(40), dp(15));
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(gold); bg.setCornerRadius(dp(28));
        btn.setBackground(bg);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.topMargin = dp(36);
        btn.setLayoutParams(lp);
        btn.setOnClickListener(v -> {
            try { a.startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(apk)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)); }
            catch (Exception ignored) { }
        });
        box.addView(btn);

        a.setContentView(box);
    }

    boolean blocking() { return shown; }
}
