package com.jagan.wherewasi.record

import android.Manifest.permission.ACCESS_BACKGROUND_LOCATION
import android.Manifest.permission.ACCESS_FINE_LOCATION
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager.PERMISSION_GRANTED
import android.util.Log
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.ExistingWorkPolicy
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.withTimeoutOrNull
import java.util.concurrent.TimeUnit

// Its one job: if I want recording on and it's off, start it again, or tell me.
// Android may close the app at any time, for example when memory is low. That must never go unnoticed (D45).
object KeepRecording {
    const val EVERY_15_MINUTES = "keep-recording"
    const val NOW = "keep-recording-now"
    private const val PATIENCE_MS = 10_000L

    // What I asked for with Start and Stop. Saved on the phone, so it is still known after the app was closed.
    fun wanted(context: Context) = notes(context).getBoolean("wanted", false)

    fun want(context: Context, on: Boolean) {
        notes(context).edit().putBoolean("wanted", on).commit()     // at once: the app may be closed any moment
        if (!on) Trouble.clear(context)
    }

    private fun notes(context: Context) = context.getSharedPreferences("recording", Context.MODE_PRIVATE)

    // From the background Android only allows this with location "all the time".
    fun mayStartAlone(context: Context) = listOf(ACCESS_FINE_LOCATION, ACCESS_BACKGROUND_LOCATION)
        .all { context.checkSelfPermission(it) == PERMISSION_GRANTED }

    suspend fun check(context: Context) {
        if (!wanted(context) || RecorderService.isRecording.value) return
        val on = mayStartAlone(context) && tryToStart(context)
        if (!on && wanted(context)) Trouble.tell(context)       // I may have pressed Stop in the meantime
    }

    private suspend fun tryToStart(context: Context): Boolean = try {
        RecorderService.start(context)
        withTimeoutOrNull(PATIENCE_MS) { RecorderService.isRecording.first { it } } != null
    } catch (problem: IllegalStateException) {      // Android says: not from the background
        Log.w("KeepRecording", "Recording could not start again", problem)
        false
    }

    // No internet needed for this one. KEEP: the timer that is already running just goes on.
    fun everyFifteenMinutes(context: Context) {
        WorkManager.getInstance(context).enqueueUniquePeriodicWork(
            EVERY_15_MINUTES, ExistingPeriodicWorkPolicy.KEEP,
            PeriodicWorkRequestBuilder<KeepRecordingWorker>(15, TimeUnit.MINUTES).build(),
        )
    }

    fun soon(context: Context) {
        WorkManager.getInstance(context)
            .enqueueUniqueWork(NOW, ExistingWorkPolicy.REPLACE, OneTimeWorkRequestBuilder<KeepRecordingWorker>().build())
    }
}

class KeepRecordingWorker(context: Context, job: WorkerParameters) : CoroutineWorker(context, job) {
    override suspend fun doWork(): Result {
        KeepRecording.check(applicationContext)
        return Result.success()
    }
}

// The phone was switched on, or a new version of the app was installed. Both end the recording.
class AfterRestart : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action in listOf(Intent.ACTION_BOOT_COMPLETED, Intent.ACTION_MY_PACKAGE_REPLACED)) KeepRecording.soon(context)
    }
}
