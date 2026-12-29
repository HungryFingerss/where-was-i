package com.jagan.wherewasi.send

import android.content.Context
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import com.jagan.wherewasi.WhereWasIApp
import java.util.concurrent.TimeUnit

// Its one job: decide when to send. Android's WorkManager does the waiting: it remembers the work even if the phone
// restarts, and because every job needs internet, work that was held up runs when the connection comes back.
object AutoSend {
    const val ENOUGH = 20
    const val EVERY_15_MINUTES = "send-every-15-minutes"
    const val SOON = "send-soon"

    private val internet = Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()

    // Safe to call every time the app starts: KEEP means the timer that is already running just goes on.
    fun everyFifteenMinutes(context: Context) {
        val work = PeriodicWorkRequestBuilder<SendWorker>(15, TimeUnit.MINUTES).setConstraints(internet).build()
        WorkManager.getInstance(context)
            .enqueueUniquePeriodicWork(EVERY_15_MINUTES, ExistingPeriodicWorkPolicy.KEEP, work)
    }

    // Called after every saved point. 20 waiting is a batch worth sending now.
    fun ifEnough(context: Context, waiting: Int) {
        if (waiting >= ENOUGH) soon(context)
    }

    // If one is already waiting or running, that one is enough.
    fun soon(context: Context) {
        val work = OneTimeWorkRequestBuilder<SendWorker>()
            .setConstraints(internet)
            .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 1, TimeUnit.MINUTES)
            .addTag(SOON)
            .build()
        WorkManager.getInstance(context).enqueueUniqueWork(SOON, ExistingWorkPolicy.KEEP, work)
    }
}

class SendWorker(context: Context, private val job: WorkerParameters) : CoroutineWorker(context, job) {
    override suspend fun doWork(): Result {
        val app = applicationContext as WhereWasIApp
        val points = app.sender.send()
        val told = app.addressBook.tell()       // where notifications go. Mostly there is nothing to tell
        val result = if (told) points else Sent.TryLater("The server didn't get this phone's address")
        return after(result, soon = AutoSend.SOON in job.tags)
    }

    companion object {
        // Only a failed "soon" job tries again by itself, waiting longer each time. The 15-minute job simply comes round
        // again, and after a lost login there is nothing to do until I log in.
        fun after(result: Sent, soon: Boolean): Result =
            if (result is Sent.TryLater && soon) Result.retry() else Result.success()
    }
}
