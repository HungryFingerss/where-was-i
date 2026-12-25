package com.jagan.wherewasi

import android.app.AlarmManager
import android.content.Context
import android.content.Intent
import android.os.Looper
import android.os.SystemClock
import androidx.test.core.app.ApplicationProvider
import com.jagan.wherewasi.record.Heartbeat
import com.jagan.wherewasi.record.RecorderService
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.shadows.ShadowAlarmManager

@RunWith(RobolectricTestRunner::class)
class HeartbeatTest {
    private val context = ApplicationProvider.getApplicationContext<Context>()
    private val alarms = shadowOf(context.getSystemService(AlarmManager::class.java))
    private var beats = 0
    private val heartbeat = Heartbeat(context) { beats++ }

    private fun minutesToNext(): Long {
        assertEquals("only one alarm may wait", 1, alarms.scheduledAlarms.size)
        return (alarms.scheduledAlarms[0].triggerAtMs - SystemClock.elapsedRealtime()) / 60_000
    }

    // What Android does when the alarm goes off.
    private fun ring() {
        context.sendBroadcast(Intent(Heartbeat.ACTION).setPackage(context.packageName))
        shadowOf(Looper.getMainLooper()).idle()
    }

    @Test fun `the first beat waits 3 quiet minutes`() {
        heartbeat.start()
        assertEquals(3, minutesToNext())
        assertEquals(0, beats)
    }

    @Test fun `after a beat it waits 15 minutes, again and again`() {
        heartbeat.start()
        repeat(3) { ring(); assertEquals(15, minutesToNext()) }
        assertEquals(3, beats)
    }

    @Test fun `moving starts it over`() {
        heartbeat.start()
        ring()
        heartbeat.moved()
        assertEquals(3, minutesToNext())
    }

    @Test fun `stopping ends it, even if an alarm was already on its way`() {
        heartbeat.start()
        heartbeat.stop()
        assertTrue(alarms.scheduledAlarms.isEmpty())
        ring()
        assertEquals(0, beats)
    }

    @Test fun `it can wake a sleeping phone, and is exact when the phone allows it`() {
        ShadowAlarmManager.setCanScheduleExactAlarms(true)
        heartbeat.start()
        val alarm = alarms.scheduledAlarms[0]
        assertEquals(AlarmManager.ELAPSED_REALTIME_WAKEUP, alarm.type)
        assertTrue(alarm.isAllowWhileIdle)
        assertEquals(0L, alarm.windowLengthMs)
    }

    @Test fun `it still beats when the phone doesn't allow exact alarms`() {
        ShadowAlarmManager.setCanScheduleExactAlarms(false)
        heartbeat.start()
        assertEquals(3, minutesToNext())
        assertTrue(alarms.scheduledAlarms[0].isAllowWhileIdle)
    }

    @Test fun `a careful reading is never an old one`() {
        assertEquals(0L, RecorderService.carefulReading().maxUpdateAgeMillis)
    }
}
