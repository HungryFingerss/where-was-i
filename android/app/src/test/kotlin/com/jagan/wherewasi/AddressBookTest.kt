package com.jagan.wherewasi

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import com.jagan.wherewasi.push.AddressBook
import com.jagan.wherewasi.push.PushAddress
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
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner

// A pretend server. Made-up addresses only.
@RunWith(RobolectricTestRunner::class)
class AddressBookTest {
    private class Drawer(var tokens: Tokens?) : TokenStore {
        override fun load() = tokens
        override fun save(tokens: Tokens) { this.tokens = tokens }
        override fun clear() { tokens = null }
    }

    private val context = ApplicationProvider.getApplicationContext<Context>()
    private var clock = 1_000_000_000_000L
    private val address = PushAddress(context) { clock }
    private val drawer = Drawer(Tokens("ticket-1", "refresh-1", Long.MAX_VALUE))
    private val server = MockWebServer()
    private lateinit var book: AddressBook

    @Before fun open() {
        server.start()
        val at = server.url("/").toString().trimEnd('/')
        book = AddressBook(Hub(OkHttpClient(), at, Account(OkHttpClient(), at, "public-key", drawer) { 0 }), address)
    }

    @After fun close() = server.close()

    private fun next(code: Int) = server.enqueue(MockResponse.Builder().code(code).body("""{"saved": true}""").build())
    private fun last(): Pair<String, String> = server.takeRequest().let { it.url.encodedPath to it.body!!.utf8() }

    @Test fun `nothing to tell before Google gave an address`() = runBlocking {
        assertTrue(book.tell())
        assertEquals(0, server.requestCount)
    }

    @Test fun `it is told once, and again only when it changes or a day has passed`() = runBlocking {
        repeat(3) { next(200) }
        address.save("first-address")
        repeat(3) { assertTrue(book.tell()) }
        assertEquals(1, server.requestCount)
        val phone = address.phoneId
        assertEquals("/phone" to """{"id":"$phone","google_id":"first-address"}""", last())

        address.save("second-address")
        book.tell()
        assertEquals("/phone" to """{"id":"$phone","google_id":"second-address"}""", last())     // the same phone

        clock += 19 * 3_600_000L
        book.tell()
        assertEquals(2, server.requestCount)
        clock += 2 * 3_600_000L
        book.tell()
        assertEquals(3, server.requestCount)
    }

    @Test fun `a server that says no is told again later`() = runBlocking {
        address.save("first-address")
        next(503)
        assertFalse(book.tell())
        next(200)
        assertTrue(book.tell())
        assertNull(address.toTell())
    }

    @Test fun `no internet means later, not never`() = runBlocking {
        address.save("first-address")
        server.close()
        assertFalse(book.tell())
        assertEquals("first-address", address.toTell())
    }

    @Test fun `logged out there is nobody to tell`() = runBlocking {
        drawer.clear()
        address.save("first-address")
        assertTrue(book.tell())
        assertEquals(0, server.requestCount)
        assertEquals("first-address", address.toTell())     // so it goes out after the next login
    }

    @Test fun `goodbye goes out while the login still works, and a new login tells again`() = runBlocking {
        repeat(2) { next(200) }
        address.save("first-address")
        book.tell()
        last()
        book.leave { drawer.clear() }
        assertEquals("/phone/off" to """{"id":"${address.phoneId}"}""", last())
        assertNull(drawer.tokens)
        assertEquals("first-address", address.toTell())
    }

    @Test fun `without internet I can still log out`() = runBlocking {
        server.close()
        book.leave { drawer.clear() }
        assertNull(drawer.tokens)
    }

    @Test fun `the phone keeps its own name after a restart`() {
        assertEquals(address.phoneId, PushAddress(context).phoneId)
    }
}
