package app.gotrekker.links;

import android.content.Context;
import android.content.SharedPreferences;

import java.util.ArrayList;
import java.util.List;

/** One shared record of Instagram downloads (share card + background queue): ≥60 s apart, ≤60 per hour, ≤300 per day. */
final class IgPace {
    private static SharedPreferences p(Context c) { return c.getApplicationContext().getSharedPreferences("igpace", Context.MODE_PRIVATE); }

    static synchronized List<Long> log(Context c) {
        List<Long> out = new ArrayList<>();
        long now = System.currentTimeMillis();
        for (String s : p(c).getString("log", "").split(",")) {
            try { long t = Long.parseLong(s); if (now - t < 86400000L) out.add(t); } catch (Exception ignored) { }
        }
        return out;
    }

    static synchronized boolean free(Context c) {
        List<Long> l = log(c);
        long now = System.currentTimeMillis();
        if (!l.isEmpty() && now - l.get(l.size() - 1) < 60000) return false;
        int hour = 0; for (long t : l) if (now - t < 3600000L) hour++;
        return hour < 60 && l.size() < 300;
    }

    static synchronized void mark(Context c) {
        List<Long> l = log(c); l.add(System.currentTimeMillis());
        StringBuilder sb = new StringBuilder();
        for (long t : l) { if (sb.length() > 0) sb.append(','); sb.append(t); }
        p(c).edit().putString("log", sb.toString()).apply();
    }
}
