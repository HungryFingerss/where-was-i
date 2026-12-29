package com.jagan.wherewasi

import android.Manifest.permission.ACCESS_BACKGROUND_LOCATION
import android.Manifest.permission.ACCESS_FINE_LOCATION
import android.app.Application
import android.app.NotificationManager
import android.content.Intent
import androidx.test.core.app.ApplicationProvider
import androidx.work.Configuration
import androidx.work.WorkManager
import androidx.work.testing.WorkManagerTestInitHelper
import com.jagan.wherewasi.record.AfterRestart
import com.jagan.wherewasi.record.KeepRecording
import com.jagan.wherewasi.record.RecorderService
import com.jagan.wherewasi.record.Trouble
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf

// The recorder itself never really starts here: the tests only see whether Android was asked to start it.
@RunWith(RobolectricTestRunner::class)
class KeepRecordingTest {
    private val app = ApplicationProvider.getApplicationContext<Application>()
    private val notifications = shadowOf(app.getSystemService(NotificationManager::class.java))

    private fun allowAllTheTime() = shadowOf(app).grantPermissions(ACCESS_FINE_LOCATION, ACCESS_BACKGROUND_LOCATION)
    private fun asked() = shadowOf(app).nextStartedService?.component?.className

    @Test fun `never started, or stopped by me, stays off and quiet`() = runTest {
        allowAllTheTime()
        KeepRecording.check(app)
        RecorderService.start(app)
        asked()
        RecorderService.stop(app)
        assertFalse(KeepRecording.wanted(app))
        KeepRecording.check(app)
        assertNull(asked())
        assertEquals(0, notifications.size())
    }

    @Test fun `closed by the phone, it is started again`() = runTest {
        allowAllTheTime()
        KeepRecording.want(app, true)
        KeepRecording.check(app)
        assertEquals(RecorderService::class.java.name, asked())
    }

    @Test fun `it was asked to start but didn't, so I am told, once`() = runTest {
        allowAllTheTime()
        KeepRecording.want(app, true)
        repeat(3) { KeepRecording.check(app) }
        assertEquals(1, notifications.size())
        assertEquals(Trouble.CHANNEL_ID, notifications.allNotifications.single().channelId)
    }

    @Test fun `without all the time it doesn't even try, and tells me`() = runTest {
        shadowOf(app).grantPermissions(ACCESS_FINE_LOCATION)
        KeepRecording.want(app, true)
        KeepRecording.check(app)
        assertNull(asked())
        assertEquals(1, notifications.size())
    }

    @Test fun `stop takes the notification away`() = runTest {
        KeepRecording.want(app, true)
        KeepRecording.check(app)
        RecorderService.stop(app)
        assertEquals(0, notifications.size())
    }

    @Test fun `after switching the phone on it looks at once`() {
        WorkManagerTestInitHelper.initializeTestWorkManager(app, Configuration.Builder().build())
        fun jobs() = WorkManager.getInstance(app).getWorkInfosForUniqueWork(KeepRecording.NOW).get().map { it.id }
        val before = jobs()
        AfterRestart().onReceive(app, Intent("something.else"))
        assertEquals(before, jobs())
        AfterRestart().onReceive(app, Intent(Intent.ACTION_BOOT_COMPLETED))
        assertTrue(jobs() != before && jobs().size == 1)
    }
}
