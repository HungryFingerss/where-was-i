package com.jagan.wherewasi

import com.jagan.wherewasi.send.Account
import com.jagan.wherewasi.send.LogIn
import com.jagan.wherewasi.send.TokenStore
import com.jagan.wherewasi.send.Tokens
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import mockwebserver3.Dispatcher
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import mockwebserver3.RecordedRequest
import mockwebserver3.SocketEffect
import okhttp3.OkHttpClient
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Before
import org.junit.Test
import java.io.IOException

// A pretend login service with Supabase's own rules (supabase.com/docs/guides/auth/sessions):
// a refresh token works once; the one just before the newest gives the newest again; anything older ends the login.
class StayLoggedInTest {
    private class Drawer : TokenStore {
        var tokens: Tokens? = null
        var broken = false
        override fun load() = if (broken) throw IOException("busy") else tokens
        override fun save(tokens: Tokens) { if (broken) throw IOException("busy"); this.tokens = tokens }
        override fun clear() { tokens = null }
    }

    private val hour = 3_600_000L
    private var clock = 0L
    private var newest = 0              // the number of the refresh token the service gave last
    private var ended = false
    private var swaps = 0
    private var loseReplies = 0
    private var trouble: MockResponse? = null
    private var loggedOutAtService = false

    private val drawer = Drawer()
    private val server = MockWebServer()
    private lateinit var account: Account

    private fun reply(code: Int, body: String) = MockResponse.Builder().code(code).body(body).build()
    private fun refuse(why: String) = reply(400, """{"code": 400, "error_code": "$why", "msg": "no"}""")
    private fun tokens() =
        reply(200, """{"access_token": "ticket-$newest", "refresh_token": "$newest", "expires_in": 3600}""")

    @Before fun open() {
        server.dispatcher = object : Dispatcher() {
            @Synchronized override fun dispatch(request: RecordedRequest): MockResponse {
                if (request.url.encodedPath == "/auth/v1/logout") { loggedOutAtService = true; return reply(204, "") }
                trouble?.let { return it }
                if (request.url.queryParameter("grant_type") == "password") { newest++; return tokens() }
                swaps++
                val shown = Json.parseToJsonElement(request.body!!.utf8()).jsonObject["refresh_token"]!!
                    .jsonPrimitive.content.toInt()
                when {
                    ended -> return refuse("session_not_found")
                    shown == newest -> newest++
                    shown < newest - 1 -> { ended = true; return refuse("refresh_token_already_used") }
                }
                if (loseReplies > 0) {
                    loseReplies--
                    return MockResponse.Builder().onRequestStart(SocketEffect.CloseSocket()).build()
                }
                return tokens()
            }
        }
        server.start()
        account = Account(
            OkHttpClient.Builder().retryOnConnectionFailure(false).build(),
            server.url("/").toString().trimEnd('/'), "public-key", drawer,
        ) { clock }
        runBlocking { assertEquals(LogIn.OK, account.logIn("me@example.com", "made-up")) }
    }

    @After fun close() = server.close()

    @Test fun `a whole month of hourly tickets, with one login`() = runBlocking {
        repeat(30 * 24) { clock += hour; assertEquals("ticket-${it + 2}", account.ticket()) }
        assertEquals(720, swaps)
        assertEquals(true, account.loggedIn.value)
    }

    @Test fun `offline for a year, then straight back in`() = runBlocking {
        clock += 365 * 24 * hour
        assertEquals("ticket-2", account.ticket())
    }

    @Test fun `ten asking at once swap only once`() = runBlocking {
        clock += hour
        val got = List(10) { async(kotlinx.coroutines.Dispatchers.Default) { account.ticket() } }.awaitAll()
        assertEquals(setOf("ticket-2"), got.toSet())
        assertEquals(1, swaps)
    }

    @Test fun `the new refresh token is saved before the ticket is handed out`() = runBlocking {
        clock += hour
        account.ticket()
        assertEquals("2", drawer.tokens!!.refresh)
    }

    @Test fun `a lost reply doesn't log me out`() = runBlocking {
        clock += hour
        loseReplies = 1
        assertThrows(IOException::class.java) { runBlocking { account.ticket() } }
        assertEquals("1", drawer.tokens!!.refresh)          // the service has moved on, the phone hasn't
        clock += 48 * hour
        assertEquals("ticket-2", account.ticket())
        clock += hour
        assertEquals("ticket-3", account.ticket())
    }

    @Test fun `trouble at the login service never logs me out`() = runBlocking {
        clock += hour
        val troubles = listOf(
            reply(401, """{"message": "Invalid API key"}"""), reply(400, """{"error_code": "validation_failed"}"""),
            reply(403, "<html>blocked</html>"), reply(429, """{"error_code": "over_request_rate_limit"}"""),
            reply(500, ""), reply(200, "<html>hotel wifi: please log in</html>"),
        )
        for (one in troubles) {
            trouble = one
            assertThrows(IOException::class.java) { runBlocking { account.ticket() } }
            assertEquals(true, account.loggedIn.value)
        }
        trouble = null
        assertEquals("ticket-2", account.ticket())
    }

    @Test fun `a phone that can't open the saved login right now keeps it`() = runBlocking {
        drawer.broken = true
        assertThrows(IOException::class.java) { runBlocking { account.ticket() } }
        account.check()
        assertEquals(true, account.loggedIn.value)
        drawer.broken = false
        assertEquals("ticket-1", account.ticket())
    }

    @Test fun `if the service really ended the login, it says so`() = runBlocking {
        clock += hour
        ended = true
        assertNull(account.ticket())
        assertEquals(false, account.loggedIn.value)
    }

    @Test fun `logging out myself works, with or without internet`() = runBlocking {
        account.logOut()
        assertEquals(true, loggedOutAtService)
        assertNull(drawer.tokens)
        account.logIn("me@example.com", "made-up")
        server.close()
        account.logOut()
        assertNull(drawer.tokens)
        assertEquals(false, account.loggedIn.value)
    }
}
