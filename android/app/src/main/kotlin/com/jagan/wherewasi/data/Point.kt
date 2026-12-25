package com.jagan.wherewasi.data

import android.location.Location
import androidx.room.Entity
import androidx.room.Index
import androidx.room.PrimaryKey
import java.util.UUID

// One raw reading from the phone. Written once, never edited.
@Entity(tableName = "points", indices = [Index("time")])
data class Point(
    @PrimaryKey val id: String,     // made once, here, so sending a point twice can never save it twice
    val time: Long,                 // UTC, milliseconds since 1970
    val lat: Double,
    val lon: Double,
    val accuracyM: Float?,          // metres: how unsure the phone was
    val speed: Float?,              // metres per second
    val provider: String,
    val battery: Int?,              // percent
)

fun Location.toPoint(battery: Int?) = Point(
    id = UUID.randomUUID().toString(),
    time = time,
    lat = latitude,
    lon = longitude,
    accuracyM = if (hasAccuracy()) accuracy else null,
    speed = if (hasSpeed()) speed else null,
    provider = provider ?: "unknown",
    battery = battery,
)
