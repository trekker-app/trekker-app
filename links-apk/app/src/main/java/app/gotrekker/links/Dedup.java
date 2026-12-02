package app.gotrekker.links;

import android.content.Context;
import android.content.SharedPreferences;
import android.net.Uri;

import java.io.InputStream;
import java.security.MessageDigest;
import java.util.HashSet;
import java.util.Set;

/** Remembers (on the phone) the gallery files already sent, by a fingerprint of their content, so the same video isn't sent twice. */
final class Dedup {
    private static SharedPreferences p(Context c) { return c.getApplicationContext().getSharedPreferences("sent", Context.MODE_PRIVATE); }

    static String hash(Context c, Uri u) {
        try (InputStream in = c.getContentResolver().openInputStream(u)) {
            if (in == null) return null;
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            byte[] buf = new byte[1 << 16]; int r;
            while ((r = in.read(buf)) > 0) md.update(buf, 0, r);
            StringBuilder sb = new StringBuilder();
            for (byte b : md.digest()) sb.append(String.format("%02x", b));
            return sb.toString();
        } catch (Exception e) { return null; }
    }

    static synchronized boolean seen(Context c, String h) {
        return h != null && p(c).getStringSet("h", new HashSet<>()).contains(h);
    }

    static synchronized void mark(Context c, String h) {
        if (h == null) return;
        Set<String> s = new HashSet<>(p(c).getStringSet("h", new HashSet<>()));
        s.add(h);
        p(c).edit().putStringSet("h", s).apply();
    }
}
