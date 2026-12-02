package app.gotrekker.links;

import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.Parcelable;

import java.util.ArrayList;
import java.util.List;

/** Opened from the share menu of TikTok, Instagram or the gallery (a link, a video or screenshots). */
public class ShareActivity extends MainActivity {
    @Override protected String mode() { return "share"; }
    @Override protected String sharedText() {
        Intent i = getIntent();
        if (i == null) return "";
        String t = i.getStringExtra(Intent.EXTRA_TEXT);
        String sub = i.getStringExtra(Intent.EXTRA_SUBJECT);
        return (t == null ? "" : t) + (sub != null && (t == null || !t.contains(sub)) ? " " + sub : "");
    }
    @SuppressWarnings("deprecation")
    @Override protected List<Uri> sharedFiles() {
        Intent i = getIntent();
        List<Uri> out = new ArrayList<>();
        if (i == null) return out;
        if (Intent.ACTION_SEND_MULTIPLE.equals(i.getAction())) {
            ArrayList<Parcelable> l = i.getParcelableArrayListExtra(Intent.EXTRA_STREAM);
            if (l != null) for (Parcelable p : l) if (p instanceof Uri) out.add((Uri) p);
        } else {
            Parcelable p = i.getParcelableExtra(Intent.EXTRA_STREAM);
            if (p instanceof Uri) out.add((Uri) p);
        }
        while (out.size() > 20) out.remove(out.size() - 1);
        return out;
    }
}
