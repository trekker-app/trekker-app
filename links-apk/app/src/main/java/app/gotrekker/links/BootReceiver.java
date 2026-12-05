package app.gotrekker.links;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** After the phone restarts, start listening for Instagram downloads again (if Ahmed turned it on). */
public class BootReceiver extends BroadcastReceiver {
    @Override public void onReceive(Context c, Intent i) { try { if (IgWatch.on(c)) IgWatch.schedule(c); } catch (Throwable ignored) { } }
}
