package com.jagan.wherewasi

import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import com.jagan.wherewasi.data.PhoneDatabase
import com.jagan.wherewasi.data.Point
import com.jagan.wherewasi.send.Account
import com.jagan.wherewasi.send.Hub
import com.jagan.wherewasi.send.LogIn
import com.jagan.wherewasi.send.Sender
import com.jagan.wherewasi.send.Sent
import com.jagan.wherewasi.send.TokenStore
import com.jagan.wherewasi.send.Tokens
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import mockwebserver3.Dispatcher
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import mockwebserver3.RecordedRequest
import okhttp3.OkHttpClient
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner

// A pretend server that answers like the real one. Made-up places only.
@RunWith(RobolectricTestRunner::class)
class SendTest {
    private class Drawer(var tokens: Tokens?) : TokenStore {
        override fun load() = tokens
        override fun save(tokens: Tokens) { this.tokens = tokens }
        override fun clear() { tokens = null }
    }

    private var clock = 1_000_000L
    private val drawer = Drawer(Tokens("ticket-1", "refresh-1", clock + 3_600_000))
    private val database = Room.inMemoryDatabaseBuilder(
        ApplicationProvider.getApplicationContext(), PhoneDatabase::class.java
    ).build()
    private val server = MockWebServer()
    private val http = OkHttpClient()
    private lateinit var account: Account
    private lateinit var sender: Sender

    private val batches = mutableListOf<List<String>>()
    private val tickets = mutableListOf<String?>()
    private val swaps = mutableListOf<String>()
    private var onPoints: (List<String>) -> MockResponse = { ids -> saved(ids) }
    private var onLogin: () -> MockResponse = { newTokens(swaps.size + 1) }

    private fun reply(code: Int, body: String = "") = MockResponse.Builder().code(code).body(body).build()
    private fun saved(ids: List<String>) = reply(200, """{"saved": [${ids.joinToString { "\"$it\"" }}]}""")
    private fun newTokens(n: Int) =
        reply(200, """{"access_token": "ticket-$n", "refresh_token": "refresh-$n", "expires_in": 3600, "user": {}}""")

    @Before fun open() {
        server.dispatcher = object : Dispatcher() {
            override fun dispatch(request: RecordedRequest): MockResponse {
                val body = request.body!!.utf8()
                if (request.url.encodedPath == "/points") {
                    val ids = Json.parseToJsonElement(body).jsonObject["points"]!!.jsonArray
                        .map { it.jsonObject["id"]!!.jsonPrimitive.content }
                    batches += ids
                    tickets += request.headers["Authorization"]
                    return onPoints(ids)
                }
                swaps += body
                return onLogin()
            }
        }
        server.start()
        val address = server.url("/").toString().trimEnd('/')
        account = Account(http, address, "public-key", drawer) { clock }
        sender = Sender(Hub(http, address, account), database.outbox())
    }

    @After fun close() { server.close(); database.close() }

    private suspend fun record(count: Int) = repeat(count) {
        database.points().add(Point("p$it", it * 1000L, 1.5, 2.5, 8f, null, "fused", 70))
    }
    private suspend fun waiting() = database.outbox().waiting().first()
    private suspend fun kept() = database.points().count().first()

    @Test fun `everything goes, oldest first, at most 100 at a time, and stays on the phone too`() = runBlocking {
        record(230)
        assertEquals(Sent.Everything(230), sender.send())
        assertEquals(listOf(100, 100, 30), batches.map { it.size })
        assertEquals("p0", batches[0][0])
        assertEquals(0, waiting())
        assertEquals(230, kept())
    }

    @Test fun `the server gets exactly the fields it knows`() = runBlocking {
        var body = JsonObject(emptyMap())
        val normal = server.dispatcher
        server.dispatcher = object : Dispatcher() {
            override fun dispatch(request: RecordedRequest): MockResponse {
                body = Json.parseToJsonElement(request.body!!.utf8()).jsonObject["points"]!!.jsonArray[0].jsonObject
                return normal.dispatch(request)
            }
        }
        record(1)
        sender.send()
        assertEquals(setOf("id", "time", "lat", "lon", "accuracy_m", "speed", "provider", "battery"), body.keys)
        assertEquals("1970-01-01T00:00:00Z", body["time"]!!.jsonPrimitive.content)
        assertEquals("Bearer ticket-1", tickets[0])
    }

    @Test fun `only what the server names leaves the outbox`() = runBlocking {
        record(3)
        var first = true
        onPoints = { ids -> if (first) { first = false; saved(ids.take(2)) } else reply(503) }
        assertTrue(sender.send() is Sent.TryLater)
        assertEquals(1, waiting())
    }

    @Test fun `a server that is down loses nothing`() = runBlocking {
        record(3)
        onPoints = { reply(503) }
        assertTrue(sender.send() is Sent.TryLater)
        assertEquals(3, waiting())
    }

    @Test fun `no internet loses nothing`() = runBlocking {
        record(3)
        server.close()
        assertTrue(sender.send() is Sent.TryLater)
        assertEquals(3, waiting())
        assertEquals("ticket-1", drawer.tokens!!.access)
    }

    @Test fun `an answer that confirms nothing doesn't loop forever`() = runBlocking {
        record(3)
        onPoints = { saved(emptyList()) }
        assertTrue(sender.send() is Sent.TryLater)
        assertEquals(1, batches.size)
    }

    @Test fun `a bad point is set aside and the rest still go`() = runBlocking {
        record(4)
        onPoints = { ids ->
            if ("p2" in ids) reply(422, """{"detail": [{"type": "less_than_equal", "input": 91,
                "loc": ["body", "points", ${ids.indexOf("p2")}, "lat"], "msg": "too big"}]}""")
            else saved(ids)
        }
        assertEquals(Sent.Everything(3), sender.send())
        assertEquals(0, waiting())
        assertEquals(1, database.outbox().refused().first())
        assertEquals(4, kept())
    }

    @Test fun `an old ticket is swapped before it runs out`() = runBlocking {
        record(1)
        clock += 3_590_000
        assertEquals(Sent.Everything(1), sender.send())
        assertTrue("refresh-1" in swaps.single())
        assertEquals("Bearer ticket-2", tickets.single())
        assertEquals("refresh-2", drawer.tokens!!.refresh)
    }

    @Test fun `a refused ticket is swapped once and tried again`() = runBlocking {
        record(1)
        onPoints = { ids -> if (tickets.last() == "Bearer ticket-1") reply(401) else saved(ids) }
        assertEquals(Sent.Everything(1), sender.send())
        assertEquals(listOf("Bearer ticket-1", "Bearer ticket-2"), tickets)
    }

    @Test fun `when the swap is refused it asks for a new login, and the points wait`() = runBlocking {
        record(1)
        clock += 4_000_000
        onLogin = { reply(400, """{"code": 400, "error_code": "refresh_token_not_found", "msg": "Not Found"}""") }
        assertEquals(Sent.LogInFirst, sender.send())
        assertNull(drawer.tokens)
        assertEquals(false, account.loggedIn.value)
        assertEquals(1, waiting())
    }

    @Test fun `a login service that is down doesn't log me out`() = runBlocking {
        record(1)
        clock += 4_000_000
        onLogin = { reply(500) }
        assertTrue(sender.send() is Sent.TryLater)
        assertEquals("refresh-1", drawer.tokens!!.refresh)
    }

    @Test fun `logging in keeps the tokens but never the password`() = runBlocking {
        drawer.tokens = null
        assertEquals(LogIn.OK, account.logIn("me@example.com", "made-up-password"))
        assertEquals(true, account.loggedIn.value)
        assertFalse("made-up-password" in drawer.tokens.toString())
        onLogin = { reply(400, """{"code": 400, "error_code": "invalid_credentials"}""") }
        assertEquals(LogIn.WRONG, account.logIn("me@example.com", "wrong"))
        onLogin = { reply(500) }
        assertEquals(LogIn.NO_ANSWER, account.logIn("me@example.com", "made-up-password"))
    }
}
