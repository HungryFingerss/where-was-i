package com.jagan.wherewasi.record

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import com.jagan.wherewasi.R

// Its one job: say that recording is off although I want it on. Tapping it opens the app, and that starts it again.
object Trouble {
    const val CHANNEL_ID = "trouble"
    private const val NOTIFICATION_ID = 3       // the recorder has 1, the questions 2

    fun tell(context: Context) {
        val manager = context.getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(
            NotificationChannel(CHANNEL_ID, "Recording stopped", NotificationManager.IMPORTANCE_HIGH)
        )
        val openApp = PendingIntent.getActivity(
            context, 0, context.packageManager.getLaunchIntentForPackage(context.packageName), PendingIntent.FLAG_IMMUTABLE
        )
        manager.notify(NOTIFICATION_ID, Notification.Builder(context, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_recording)
            .setContentTitle("Recording has stopped")
            .setContentText("Your phone closed it. Tap to start it again")
            .setContentIntent(openApp)
            .setOnlyAlertOnce(true)             // checked every 15 minutes, but one sound is enough
            .build())
    }

    fun clear(context: Context) = context.getSystemService(NotificationManager::class.java).cancel(NOTIFICATION_ID)
}
