package com.jagan.wherewasi.push

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import com.jagan.wherewasi.R

// Shows a question from the agent as a notification. It has its own channel, so it can be muted without touching the
// quiet one that says the app is recording.
object Questions {
    const val CHANNEL_ID = "questions"          // also written in the manifest, for when the app is closed
    private const val NOTIFICATION_ID = 2       // the recorder has 1

    // Made when the app starts, not when a message comes: while the app is closed, Android draws the notification itself
    // and needs the channel to be there already.
    fun makeChannel(context: Context) {
        manager(context).createNotificationChannel(
            NotificationChannel(CHANNEL_ID, "Questions", NotificationManager.IMPORTANCE_HIGH)       // sound, and it pops up
        )
    }

    // which: two different questions stay two notifications. The same one again replaces itself.
    fun show(context: Context, which: String?, title: String?, text: String?) {
        val openApp = PendingIntent.getActivity(
            context, 0, context.packageManager.getLaunchIntentForPackage(context.packageName), PendingIntent.FLAG_IMMUTABLE
        )
        manager(context).notify(which, NOTIFICATION_ID, Notification.Builder(context, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_recording)
            .setContentTitle(title)
            .setContentText(text)
            .setStyle(Notification.BigTextStyle().bigText(text))
            .setContentIntent(openApp)
            .setAutoCancel(true)
            .build())
    }

    private fun manager(context: Context) = context.getSystemService(NotificationManager::class.java)
}
