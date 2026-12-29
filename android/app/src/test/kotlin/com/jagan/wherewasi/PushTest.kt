package com.jagan.wherewasi

import android.app.Notification
import android.app.NotificationManager
import android.content.ComponentName
import android.view.WindowManager
import androidx.test.core.app.ApplicationProvider
import androidx.work.Configuration
import androidx.work.NetworkType
import androidx.work.WorkManager
import com.google.firebase.messaging.RemoteMessage
import com.jagan.wherewasi.chat.Chat
import com.jagan.wherewasi.push.PushAddress
import com.jagan.wherewasi.push.PushService
import com.jagan.wherewasi.push.Questions
import com.jagan.wherewasi.push.TellServer
import com.jagan.wherewasi.send.Account
import com.jagan.wherewasi.send.AutoSend
import com.jagan.wherewasi.send.Hub
import com.jagan.wherewasi.send.TokenStore
import com.jagan.wherewasi.send.Tokens
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import okhttp3.OkHttpClient
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNull
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config

// The real app, which starts its 15-minute timer on opening, so it needs a WorkManager.
class RealApp : WhereWasIApp(), Configuration.Provider {
    override val workManagerConfiguration = Configuration.Builder().build()

    // The phone's locked box for the login doesn't exist here, so a plain drawer takes its place.
    private var tokens: Tokens? = null
    private val drawer = object : TokenStore {
        override fun load() = tokens
        override fun save(tokens: Tokens) { this@RealApp.tokens = tokens }
        override fun clear() { tokens = null }
    }
    val server = MockWebServer().apply { start() }
    override val chat by lazy { Chat(Hub(OkHttpClient(), server.url("/").toString().trimEnd('/'), account)) }
    override val account by lazy { Account(OkHttpClient(), "https://example.test", "public-key", drawer) }
    fun logIn() = drawer.save(Tokens("ticket", "refresh", Long.MAX_VALUE))
}

// Nothing goes on the internet here. Google's part is played by calling the listener directly.
@RunWith(RobolectricTestRunner::class)
@Config(application = RealApp::class)       // the other tests start with an empty app
class PushTest {
    private val app = ApplicationProvider.getApplicationContext<RealApp>()
    private val manager = app.getSystemService(NotificationManager::class.java)
    private val service = Robolectric.setupService(PushService::class.java)

    @Test fun `the channel is there as soon as the app starts, and it pops up`() {
        assertEquals(NotificationManager.IMPORTANCE_HIGH, manager.getNotificationChannel(Questions.CHANNEL_ID).importance)
    }

    @Test fun `the newest ID replaces the old one, and is still there after a restart`() {
        assertNull(PushAddress(app).id.value)
        service.onRegistered("first")
        service.onRegistered("second")
        assertEquals("second", app.pushAddress.id.value)
        assertEquals("second", PushAddress(app).id.value)
    }

    @Test fun `a new address has its own job, and opening the app again starts it afresh`() {
        fun jobs(name: String) = WorkManager.getInstance(app).getWorkInfosForUniqueWork(name).get()
        val points = jobs(AutoSend.SOON).map { it.id }
        service.onRegistered("first")
        val first = jobs(TellServer.NOW).single()
        assertEquals(NetworkType.CONNECTED, first.constraints.requiredNetworkType)
        service.onRegistered("first")
        assertNotEquals(first.id, jobs(TellServer.NOW).single().id)
        assertEquals(points, jobs(AutoSend.SOON).map { it.id })        // the points are left alone
        assertEquals(1, jobs(TellServer.EVERY_DAY).size)
    }

    @Test fun `two questions are two notifications, the same one again is still one`() {
        Questions.show(app, "stop 1", "What was this place?")
        Questions.show(app, "stop 2", "And this one?")
        Questions.show(app, "stop 2", "And this one?")
        assertEquals(2, shadowOf(manager).size())
    }

    private fun fromServer(vararg data: Pair<String, String>) =
        RemoteMessage.Builder("me").setMessageId("1").apply { data.forEach { (name, value) -> addData(name, value) } }.build()

    private val question = arrayOf("which" to "stop 31", "stop" to "31", "message" to "7")
    private fun shown() = shadowOf(manager).allNotifications.single()

    @Test fun `the words of a question come from our own server`() {
        app.logIn()
        app.server.enqueue(MockResponse.Builder().body("""{"messages": [{"id": 7, "mine": false,
            "text": "You were near Mill Road (stop 31). What was it?", "at": "2030-01-02T10:00:00+00:00"}]}""").build())
        service.onMessageReceived(fromServer(*question))
        assertEquals("You were near Mill Road (stop 31). What was it?", shown().extras.getString(Notification.EXTRA_TEXT))
        assertEquals(Questions.CHANNEL_ID, shown().channelId)
        assertEquals(MainActivity::class.java.name, shadowOf(shown().contentIntent).savedIntent.component?.className)
    }

    @Test fun `if our server doesn't answer, I still hear about it, with the stop number`() {
        app.logIn()
        app.server.enqueue(MockResponse.Builder().code(503).build())
        service.onMessageReceived(fromServer(*question))
        assertEquals("I have a question about stop 31. It's in the chat.", shown().extras.getString(Notification.EXTRA_TEXT))
    }

    @Test fun `the keyboard makes the chat smaller, it doesn't push it off the screen`() {
        val screen = app.packageManager.getActivityInfo(ComponentName(app, MainActivity::class.java), 0)
        assertEquals(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE, screen.softInputMode)
    }

    @Test fun `logged out, a question about my places is not shown`() {
        service.onMessageReceived(fromServer(*question))
        assertEquals(0, shadowOf(manager).size())
    }

    @Test fun `a message without words shows nothing`() {
        app.logIn()
        service.onMessageReceived(fromServer("a" to "b"))
        assertEquals(0, shadowOf(manager).size())
    }
}
