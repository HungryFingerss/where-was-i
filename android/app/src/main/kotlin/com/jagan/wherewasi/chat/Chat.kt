package com.jagan.wherewasi.chat

import com.jagan.wherewasi.send.Account
import com.jagan.wherewasi.send.Answer
import com.jagan.wherewasi.send.Hub
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.serialization.SerializationException
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import java.io.IOException
import java.time.Instant
import java.time.OffsetDateTime

data class Message(val mine: Boolean, val text: String, val at: Instant, val id: Long? = null)      // null: typed just now

sealed interface Got<out T> {
    data class It<T>(val value: T) : Got<T>
    data class TryLater(val why: String) : Got<Nothing>
    data object LogInFirst : Got<Nothing>
}

// Its one job: talk to the agent on the server. The chat itself lives there; the phone only shows it.
class Chat(private val hub: Hub) {
    suspend fun soFar(): Got<List<Message>> = trying({ hub.get("/chat") }) { text ->
        Account.relaxed.decodeFromString<SoFar>(text).messages.map {
            Message(it.mine, it.text, OffsetDateTime.parse(it.at).toInstant(), it.id)
        }
    }

    // Rings when the agent said something by itself, so an open chat can show it at once.
    val news = MutableSharedFlow<Unit>(extraBufferCapacity = 1)

    // The words of one message, or null if they can't be had now.
    suspend fun wordsOf(id: Long): String? = (soFar() as? Got.It)?.value?.find { it.id == id }?.text

    suspend fun ask(words: String): Got<String> =
        trying({ hub.post("/ask", Json.encodeToString(Question(words))) }) { Account.relaxed.decodeFromString<Reply>(it).reply }

    private suspend fun <T> trying(call: suspend () -> Answer?, read: (String) -> T): Got<T> = try {
        val answer = call()
        when (answer?.code) {
            null -> Got.LogInFirst
            200 -> Got.It(read(answer.text))
            401 -> Got.TryLater("The server doesn't accept this login")
            422 -> Got.TryLater("That message is too long")
            else -> Got.TryLater("The agent can't answer right now (${answer.code})")
        }
    } catch (_: IOException) {
        Got.TryLater("I can't reach the server. Check the internet")
    } catch (_: SerializationException) {
        Got.TryLater("The server gave an answer I can't read")
    }

    @Serializable private data class Question(val text: String)
    @Serializable private data class Reply(val reply: String)
    @Serializable private data class SoFar(val messages: List<Said>)
    @Serializable private data class Said(val id: Long, val mine: Boolean, val text: String, val at: String)
}
