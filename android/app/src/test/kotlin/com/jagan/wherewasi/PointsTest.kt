package com.jagan.wherewasi

import android.database.sqlite.SQLiteConstraintException
import android.location.Location
import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import com.jagan.wherewasi.data.PhoneDatabase
import com.jagan.wherewasi.data.toPoint
import com.jagan.wherewasi.record.RecorderService
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.test.runTest
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner

// Made-up places only, never real ones.
@RunWith(RobolectricTestRunner::class)
class PointsTest {
    private val database = Room.inMemoryDatabaseBuilder(
        ApplicationProvider.getApplicationContext(), PhoneDatabase::class.java
    ).build()
    private val points = database.points()

    @After fun close() = database.close()

    private fun reading(at: Long) = Location("fused").apply {
        time = at; latitude = 1.5; longitude = 2.5; accuracy = 8f
    }

    @Test fun `a reading becomes a point with nothing changed`() {
        val point = reading(1000).apply { speed = 1.25f }.toPoint(battery = 70)
        assertEquals(1000L, point.time)
        assertEquals(1.5, point.lat, 0.0)
        assertEquals(2.5, point.lon, 0.0)
        assertEquals(8f, point.accuracyM)
        assertEquals(1.25f, point.speed)
        assertEquals("fused", point.provider)
        assertEquals(70, point.battery)
    }

    @Test fun `what the phone doesn't know stays empty, not zero`() {
        val point = Location("fused").toPoint(battery = null)
        assertNull(point.speed)
        assertNull(point.accuracyM)
        assertNull(point.battery)
    }

    @Test fun `every point gets its own id`() {
        assertNotEquals(reading(1).toPoint(null).id, reading(1).toPoint(null).id)
    }

    @Test fun `the latest point is the newest by time, not the last one saved`() = runTest {
        val newer = reading(2000).toPoint(null)
        points.add(newer)
        points.add(reading(1000).toPoint(null))
        assertEquals(2, points.count().first())
        assertEquals(newer, points.latest().first())
    }

    @Test fun `the same id can't be saved twice`() {
        val point = reading(1000).toPoint(null)
        assertThrows(SQLiteConstraintException::class.java) {
            runTest { points.add(point); points.add(point) }
        }
    }

    @Test fun `asks for a reading every 25 metres`() {
        assertEquals(25f, RecorderService.everyMove().minUpdateDistanceMeters)
    }
}
