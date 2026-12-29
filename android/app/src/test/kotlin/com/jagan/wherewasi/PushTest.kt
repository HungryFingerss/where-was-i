package com.jagan.wherewasi

import android.app.Notification
import android.app.NotificationManager
import androidx.core.os.bundleOf
import androidx.test.core.app.ApplicationProvider
import androidx.work.Configuration
import com.google.firebase.messaging.RemoteMessage
import com.jagan.wherewasi.push.PushAddress
import com.jagan.wherewasi.push.PushService
import com.jagan.wherewasi.push.Questions
import org.junit.Assert.assertEquals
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
}

// Nothing goes on the internet here. Google's part is played by calling the listener directly.
@RunWith(RobolectricTestRunner::class)
@Config(application = RealApp::class)       // the other tests start with an empty app
class PushTest {
    private val app = ApplicationProvider.getApplicationContext<WhereWasIApp>()
    private val manager = app.getSystemService(NotificationManager::class.java)
    private val service = Robolectric.setupService(PushService::class.java)

    @Test fun `the channel is there as soon as the app starts, and it pops up`() {
        assertEquals(NotificationManager.IMPORTANCE_HIGH, manager.getNotificationChannel(Questions.CHANNEL_ID).importance)
    }

    @Test fun `the channel name in the manifest is the same one`() {
        val written = app.packageManager.getApplicationInfo(app.packageName, 128).metaData      // 128: with the extra lines
        assertEquals(Questions.CHANNEL_ID, written.getString("com.google.firebase.messaging.default_notification_channel_id"))
    }

    @Test fun `the newest ID replaces the old one, and is still there after a restart`() {
        assertNull(PushAddress(app).id.value)
        service.onRegistered("first")
        service.onRegistered("second")
        assertEquals("second", app.pushAddress.id.value)
        assertEquals("second", PushAddress(app).id.value)
    }

    @Test fun `two questions are two notifications, the same one again is still one`() {
        Questions.show(app, "stop 1", "Where Was I", "What was this place?")
        Questions.show(app, "stop 2", "Where Was I", "And this one?")
        Questions.show(app, "stop 2", "Where Was I", "And this one?")
        assertEquals(2, shadowOf(manager).size())
    }

    @Test fun `a message while the app is open is shown by us, with its words`() {
        val fromGoogle = bundleOf("google.message_id" to "1", "gcm.n.e" to "1",
            "gcm.n.title" to "Where Was I", "gcm.n.body" to "What was this place?")
        service.onMessageReceived(RemoteMessage(fromGoogle))
        val shown = shadowOf(manager).allNotifications.single()
        assertEquals("What was this place?", shown.extras.getString(Notification.EXTRA_TEXT))
        assertEquals(Questions.CHANNEL_ID, shown.channelId)
    }

    @Test fun `a message without words shows nothing`() {
        service.onMessageReceived(RemoteMessage.Builder("me").setMessageId("1").addData("a", "b").build())
        assertEquals(0, shadowOf(manager).size())
    }
}
