package com.jagan.wherewasi.record

import android.app.AlarmManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.SystemClock
import androidx.core.content.ContextCompat

// Its one job: notice that the phone has gone quiet, and say when to take a reading.
// Quiet for 3 minutes: one beat. Still quiet: one more every 15 minutes. Any movement starts it over.
class Heartbeat(private val context: Context, private val onBeat: () -> Unit) {
    private val alarms = context.getSystemService(AlarmManager::class.java)

    // Only this app can send this message, and nobody hears it once the recorder has stopped.
    private val message = PendingIntent.getBroadcast(
        context, 0, Intent(ACTION).setPackage(context.packageName), PendingIntent.FLAG_IMMUTABLE
    )

    private val listener = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            wakeIn(STILL_HERE_MS)       // set the next one first, so a failed reading can't end the heartbeat
            onBeat()
        }
    }

    fun start() {
        ContextCompat.registerReceiver(context, listener, IntentFilter(ACTION), ContextCompat.RECEIVER_NOT_EXPORTED)
        wakeIn(GONE_QUIET_MS)
    }

    fun moved() = wakeIn(GONE_QUIET_MS)

    fun stop() {
        alarms.cancel(message)
        context.unregisterReceiver(listener)
    }

    // A new alarm replaces the old one, so there is never more than one waiting.
    private fun wakeIn(wait: Long) {
        val at = SystemClock.elapsedRealtime() + wait
        if (alarms.canScheduleExactAlarms()) {      // true once the app's battery setting is "Unrestricted"
            alarms.setExactAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, at, message)
        } else {                                    // still wakes the phone, but Android may be late
            alarms.setAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, at, message)
        }
    }

    companion object {
        const val GONE_QUIET_MS = 3 * 60_000L
        const val STILL_HERE_MS = 15 * 60_000L
        const val ACTION = "com.jagan.wherewasi.HEARTBEAT"
    }
}
