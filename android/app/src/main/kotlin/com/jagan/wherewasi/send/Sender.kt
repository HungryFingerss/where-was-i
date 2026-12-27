package com.jagan.wherewasi.send

import com.jagan.wherewasi.data.OutboxDao
import com.jagan.wherewasi.data.Point
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.serialization.SerialName
import kotlinx.serialization.SerializationException
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.intOrNull
import java.io.IOException
import java.time.Instant

sealed interface Sent {
    data class Everything(val points: Int) : Sent
    data class TryLater(val why: String) : Sent
    data object LogInFirst : Sent
}

// Its one job: empty the outbox. A point leaves it only when the server has named that point as saved.
class Sender(
    private val hub: Hub,
    private val outbox: OutboxDao,
) {
    private val oneAtATime = Mutex()

    suspend fun send(): Sent = oneAtATime.withLock {
        try {
            sendAll()
        } catch (problem: IOException) {        // no internet, or no answer in time: the points just stay
            Sent.TryLater("Couldn't reach the server")
        }
    }

    private suspend fun sendAll(): Sent {
        var total = 0
        while (true) {
            val batch = outbox.oldest(MOST)
            if (batch.isEmpty()) return Sent.Everything(total)

            val answer = hub.post("/points", Json.encodeToString(Batch(batch.map(::outgoing)))) ?: return Sent.LogInFirst
            when (answer.code) {
                200 -> {
                    val safe = savedIds(answer.text).toSet()
                    val arrived = batch.map { it.id }.filter { it in safe }
                    if (arrived.isEmpty()) return Sent.TryLater("The server didn't confirm any points")
                    outbox.arrived(arrived)
                    total += arrived.size
                }
                // One bad point refuses the whole batch. Set it aside, or the same batch would be refused forever.
                422 -> {
                    val bad = refusals(answer.text).filterKeys { it in batch.indices }
                    if (bad.isEmpty()) return Sent.TryLater("The server refused the points")
                    bad.forEach { (place, why) -> outbox.setAside(batch[place].id, why) }
                }
                401 -> return Sent.TryLater("The server doesn't accept this login")
                else -> return Sent.TryLater("The server is busy (${answer.code})")
            }
        }
    }

    private fun savedIds(text: String): List<String> = try {
        Account.relaxed.decodeFromString<Saved>(text).saved
    } catch (_: SerializationException) {
        emptyList()
    }

    // The server points at a bad one like this: {"loc": ["body", "points", 3, "lat"], "msg": "..."}
    private fun refusals(text: String): Map<Int, String> = try {
        Account.relaxed.decodeFromString<Refused>(text).detail.mapNotNull { problem ->
            val place = (problem.loc.getOrNull(2) as? JsonPrimitive)?.intOrNull ?: return@mapNotNull null
            val field = (problem.loc.getOrNull(3) as? JsonPrimitive)?.content ?: "point"
            place to "$field: ${problem.msg}"
        }.toMap()
    } catch (_: SerializationException) {
        emptyMap()
    }

    private fun outgoing(point: Point) = Outgoing(
        id = point.id,
        time = Instant.ofEpochMilli(point.time).toString(),
        lat = point.lat,
        lon = point.lon,
        accuracy = point.accuracyM,
        speed = point.speed,
        provider = point.provider,
        battery = point.battery,
    )

    @Serializable private data class Batch(val points: List<Outgoing>)

    @Serializable
    private data class Outgoing(
        val id: String,
        val time: String,
        val lat: Double,
        val lon: Double,
        @SerialName("accuracy_m") val accuracy: Float?,
        val speed: Float?,
        val provider: String,
        val battery: Int?,
    )

    @Serializable private data class Saved(val saved: List<String>)
    @Serializable private data class Refused(val detail: List<Problem>)
    @Serializable private data class Problem(val loc: JsonArray, val msg: String)

    private companion object {
        const val MOST = 100        // the server takes at most 100 in one go
    }
}
