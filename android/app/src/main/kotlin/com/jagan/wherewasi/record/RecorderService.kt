package com.jagan.wherewasi.record

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.location.Location
import android.os.BatteryManager
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager
import android.util.Log
import com.google.android.gms.location.CurrentLocationRequest
import com.google.android.gms.location.LocationCallback
import com.google.android.gms.location.LocationRequest
import com.google.android.gms.location.LocationResult
import com.google.android.gms.location.LocationServices
import com.google.android.gms.location.Priority
import com.jagan.wherewasi.MainActivity
import com.jagan.wherewasi.R
import com.jagan.wherewasi.WhereWasIApp
import com.jagan.wherewasi.data.toPoint
import com.jagan.wherewasi.send.AutoSend
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

// Its one job: while it runs, save a point each time the phone has moved 25 metres, and one on every heartbeat.
class RecorderService : Service() {
    private val phoneLocation by lazy { LocationServices.getFusedLocationProviderClient(this) }

    private val onLocation = object : LocationCallback() {
        override fun onLocationResult(result: LocationResult) {
            heartbeat.moved()
            result.locations.forEach { save(it) }
        }
    }

    private val heartbeat by lazy { Heartbeat(this, ::takeCarefulReading) }

    // Keeps the phone awake for one reading. The time limit means it can never be left on by mistake.
    private val stayAwake by lazy {
        getSystemService(PowerManager::class.java)
            .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "WhereWasI:heartbeat")
            .apply { setReferenceCounted(false) }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (running.value) return START_STICKY      // already recording: a second start must not double it
        try {
            startForeground(NOTIFICATION_ID, notification(), ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION)
            phoneLocation.requestLocationUpdates(everyMove(), onLocation, Looper.getMainLooper())
                .addOnFailureListener { problem -> giveUp(problem) }
            heartbeat.start()
            running.value = true
            Trouble.clear(this)
        } catch (problem: SecurityException) {      // no location permission
            giveUp(problem)
        } catch (problem: IllegalStateException) {  // Android won't let it start from the background
            giveUp(problem)
        }
        return START_STICKY                         // if Android kills it for memory, ask to be started again
    }

    override fun onDestroy() {
        phoneLocation.removeLocationUpdates(onLocation)
        if (running.value) heartbeat.stop()
        running.value = false
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    // One fresh reading, never a remembered one. If the phone can't find itself in time, nothing is made up.
    private fun takeCarefulReading() {
        stayAwake.acquire(READING_LIMIT_MS + 5_000)
        try {
            phoneLocation.getCurrentLocation(carefulReading(), null).addOnCompleteListener { answer ->
                val location = if (answer.isSuccessful) answer.result else null
                val stillRecording = running.value      // Stop may have been pressed while we waited
                if (location != null && stillRecording) save(location, ::letSleep) else letSleep()
            }
        } catch (problem: SecurityException) {      // the location permission was taken away
            Log.e(TAG, "No heartbeat reading", problem)
            letSleep()
        }
    }

    private fun letSleep() {
        if (stayAwake.isHeld) stayAwake.release()
    }

    private fun save(location: Location, afterwards: () -> Unit = {}) {
        val app = application as WhereWasIApp
        val point = location.toPoint(batteryPercent())
        app.background.launch {
            try {
                app.database.points().add(point)
                AutoSend.ifEnough(app, app.database.outbox().waitingNow())
            } catch (problem: Exception) {
                Log.e(TAG, "A point was not saved", problem)
            } finally {
                afterwards()
            }
        }
    }

    private fun giveUp(problem: Exception) {
        Log.e(TAG, "Recording could not start", problem)
        stopSelf()
    }

    private fun batteryPercent(): Int? =
        getSystemService(BatteryManager::class.java)
            .getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY)
            .takeIf { it in 0..100 }

    private fun notification(): Notification {
        getSystemService(NotificationManager::class.java).createNotificationChannel(
            NotificationChannel(CHANNEL_ID, "Recording", NotificationManager.IMPORTANCE_LOW)
        )
        val openApp = PendingIntent.getActivity(
            this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE
        )
        return Notification.Builder(this, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_recording)
            .setContentTitle("Where Was I is recording")
            .setContentText("Points are saved on this phone")
            .setContentIntent(openApp)
            .setOngoing(true)
            .setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE)
            .build()
    }

    companion object {
        const val MOVE_METRES = 25f
        const val LOOK_EVERY_MS = 5_000L
        const val READING_LIMIT_MS = 30_000L
        private const val TAG = "Recorder"
        private const val CHANNEL_ID = "recording"
        private const val NOTIFICATION_ID = 1

        private val running = MutableStateFlow(false)
        val isRecording: StateFlow<Boolean> = running.asStateFlow()

        // Look every 5 seconds, but only hand over a reading that is 25 metres from the last one.
        fun everyMove(): LocationRequest =
            LocationRequest.Builder(Priority.PRIORITY_HIGH_ACCURACY, LOOK_EVERY_MS)
                .setMinUpdateDistanceMeters(MOVE_METRES)
                .build()

        fun carefulReading(): CurrentLocationRequest =
            CurrentLocationRequest.Builder()
                .setPriority(Priority.PRIORITY_HIGH_ACCURACY)
                .setMaxUpdateAgeMillis(0)
                .setDurationMillis(READING_LIMIT_MS)
                .build()

        // Start and stop are what I want, so they are remembered. See KeepRecording.
        fun start(context: Context) {
            KeepRecording.want(context, true)
            context.startForegroundService(Intent(context, RecorderService::class.java))
        }

        fun stop(context: Context) {
            KeepRecording.want(context, false)
            context.stopService(Intent(context, RecorderService::class.java))
        }
    }
}
