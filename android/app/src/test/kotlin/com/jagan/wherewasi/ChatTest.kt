package com.jagan.wherewasi

import com.jagan.wherewasi.chat.Chat
import com.jagan.wherewasi.chat.Got
import com.jagan.wherewasi.chat.time
import com.jagan.wherewasi.send.Account
import com.jagan.wherewasi.send.Hub
import com.jagan.wherewasi.send.TokenStore
import com.jagan.wherewasi.send.Tokens
import kotlinx.coroutines.runBlocking
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import okhttp3.OkHttpClient
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.time.Instant
import java.time.ZoneId

class ChatTest {
    private class Drawer(var tokens: Tokens?) : TokenStore {
        override fun load() = tokens
        override fun save(tokens: Tokens) { this.tokens = tokens }
        override fun clear() { tokens = null }
    }

    private val drawer = Drawer(Tokens("ticket-1", "refresh-1", Long.MAX_VALUE))
    private val server = MockWebServer()
    private lateinit var chat: Chat

    private fun next(code: Int, body: String = "") = server.enqueue(MockResponse.Builder().code(code).body(body).build())

    @Before fun open() {
        server.start()
        val address = server.url("/").toString().trimEnd('/')
        chat = Chat(Hub(OkHttpClient(), address, Account(OkHttpClient(), address, "public-key", drawer) { 0 }))
    }

    @After fun close() = server.close()

    @Test fun `my words go out with my ticket, and the reply comes back`() = runBlocking {
        next(200, """{"reply": "You were \"home\" 🙂"}""")
        assertEquals(Got.It("You were \"home\" 🙂"), chat.ask("where \"was\" I?\nyesterday"))
        val sent = server.takeRequest()
        assertEquals("/ask", sent.url.encodedPath)
        assertEquals("Bearer ticket-1", sent.headers["Authorization"])
        assertEquals("""{"text":"where \"was\" I?\nyesterday"}""", sent.body!!.utf8())
    }

    @Test fun `the chat so far, oldest first, with the database's own way of writing times`() = runBlocking {
        next(200, """{"messages": [{"id": 1, "mine": true, "text": "hi", "at": "2030-01-02T10:00:00.5+00:00"},
            {"id": 2, "mine": false, "text": "Hello!", "at": "2030-01-02T10:00:01+00:00"}]}""")
        val got = (chat.soFar() as Got.It).value
        assertEquals(listOf(true to "hi", false to "Hello!"), got.map { it.mine to it.text })
        assertEquals(Instant.parse("2030-01-02T10:00:00.500Z"), got[0].at)
    }

    @Test fun `the words of a question, found by its number`() = runBlocking {
        val body = """{"messages": [{"id": 7, "mine": false, "text": "What was stop 31?", "at": "2030-01-02T10:00:00+00:00"}]}"""
        repeat(2) { next(200, body) }
        assertEquals("What was stop 31?", chat.wordsOf(7))
        assertEquals(null, chat.wordsOf(8))
        next(503)
        assertEquals(null, chat.wordsOf(7))
    }

    @Test fun `a refused ticket is swapped, and the question is asked again`() = runBlocking {
        next(401)
        next(200, """{"access_token": "ticket-2", "refresh_token": "refresh-2", "expires_in": 3600}""")
        next(200, """{"reply": "Home."}""")
        assertEquals(Got.It("Home."), chat.ask("where?"))
        assertEquals(3, server.requestCount)
    }

    @Test fun `every kind of trouble has words for it`() = runBlocking {
        for (code in listOf(422, 500, 503)) { next(code); assertTrue(chat.ask("where?") is Got.TryLater) }
        next(200, "<html>")
        assertTrue(chat.ask("where?") is Got.TryLater)
        server.close()
        assertTrue(chat.ask("where?") is Got.TryLater)
        drawer.tokens = null
        assertEquals(Got.LogInFirst, chat.ask("where?"))
    }

    @Test fun `today only the time, before that the day too`() {
        val zone = ZoneId.of("Asia/Kolkata")
        val now = Instant.parse("2030-01-02T10:00:00Z")
        assertEquals("3:00 pm", time(Instant.parse("2030-01-02T09:30:00Z"), now, zone).lowercase())
        assertEquals("1 jan, 11:00 pm", time(Instant.parse("2030-01-01T17:30:00Z"), now, zone).lowercase())
    }
}
