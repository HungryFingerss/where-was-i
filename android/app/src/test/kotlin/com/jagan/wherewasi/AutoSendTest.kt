package com.jagan.wherewasi

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import androidx.work.Configuration
import androidx.work.ListenableWorker.Result
import androidx.work.NetworkType
import androidx.work.WorkInfo
import androidx.work.WorkManager
import androidx.work.testing.WorkManagerTestInitHelper
import com.jagan.wherewasi.send.AutoSend
import com.jagan.wherewasi.send.SendWorker
import com.jagan.wherewasi.send.Sent
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import java.util.concurrent.TimeUnit

@RunWith(RobolectricTestRunner::class)
class AutoSendTest {
    private val context = ApplicationProvider.getApplicationContext<Context>()

    @Before fun freshWorkManager() =
        WorkManagerTestInitHelper.initializeTestWorkManager(context, Configuration.Builder().build())

    private fun jobs(name: String): List<WorkInfo> =
        WorkManager.getInstance(context).getWorkInfosForUniqueWork(name).get()

    @Test fun `every 15 minutes, and only with internet`() {
        AutoSend.everyFifteenMinutes(context)
        val job = jobs(AutoSend.EVERY_15_MINUTES).single()
        assertEquals(TimeUnit.MINUTES.toMillis(15), job.periodicityInfo!!.repeatIntervalMillis)
        assertEquals(NetworkType.CONNECTED, job.constraints.requiredNetworkType)
    }

    @Test fun `opening the app again doesn't restart the 15 minutes`() {
        AutoSend.everyFifteenMinutes(context)
        val first = jobs(AutoSend.EVERY_15_MINUTES).single().id
        AutoSend.everyFifteenMinutes(context)
        assertEquals(first, jobs(AutoSend.EVERY_15_MINUTES).single().id)
    }

    @Test fun `19 points wait, 20 go`() {
        AutoSend.ifEnough(context, 19)
        assertTrue(jobs(AutoSend.SOON).isEmpty())
        AutoSend.ifEnough(context, 20)
        assertEquals(NetworkType.CONNECTED, jobs(AutoSend.SOON).single().constraints.requiredNetworkType)
    }

    @Test fun `offline, more points don't pile up more jobs`() {
        for (waiting in 20..60) AutoSend.ifEnough(context, waiting)
        assertEquals(1, jobs(AutoSend.SOON).size)
    }

    @Test fun `what happens after each answer`() {
        assertEquals(Result.success(), SendWorker.after(Sent.Everything(5), soon = true))
        assertEquals(Result.retry(), SendWorker.after(Sent.TryLater("busy"), soon = true))
        assertEquals(Result.success(), SendWorker.after(Sent.TryLater("busy"), soon = false))
        assertEquals(Result.success(), SendWorker.after(Sent.LogInFirst, soon = true))
    }
}
