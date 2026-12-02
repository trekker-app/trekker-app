package app.gotrekker.links;

import android.content.Intent;

/** Opened from the share menu of TikTok, Instagram, etc. */
public class ShareActivity extends MainActivity {
    @Override protected String mode() { return "share"; }
    @Override protected String sharedText() {
        Intent i = getIntent();
        if (i == null) return "";
        String t = i.getStringExtra(Intent.EXTRA_TEXT);
        String sub = i.getStringExtra(Intent.EXTRA_SUBJECT);
        return (t == null ? "" : t) + (sub != null && (t == null || !t.contains(sub)) ? " " + sub : "");
    }
}
