package com.jagan.wherewasi.push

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

// Its one job: decide when the server hears this phone's address. It has its own jobs, apart from the points, so trouble
// with one never holds up the other.
object TellServer {
    const val NOW = "tell-address-now"
    const val EVERY_DAY = "tell-address-every-day"

    private val internet = Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()

    // REPLACE: after some failed tries the old job may be waiting for many minutes. Opening the app has to try at once.
    fun now(context: Context) {
        val work = OneTimeWorkRequestBuilder<TellWorker>()
            .setConstraints(internet)
            .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 1, TimeUnit.MINUTES)
            .build()
        WorkManager.getInstance(context).enqueueUniqueWork(NOW, ExistingWorkPolicy.REPLACE, work)
    }

    // So the server's "last seen" stays true, even if I don't open the app for a week.
    fun everyDay(context: Context) {
        val work = PeriodicWorkRequestBuilder<TellWorker>(1, TimeUnit.DAYS).setConstraints(internet).build()
        WorkManager.getInstance(context).enqueueUniquePeriodicWork(EVERY_DAY, ExistingPeriodicWorkPolicy.KEEP, work)
    }
}

class TellWorker(context: Context, job: WorkerParameters) : CoroutineWorker(context, job) {
    override suspend fun doWork(): Result =
        if ((applicationContext as WhereWasIApp).addressBook.tell()) Result.success() else Result.retry()
}
