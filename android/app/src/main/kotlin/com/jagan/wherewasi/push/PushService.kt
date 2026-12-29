package com.jagan.wherewasi.push

import com.google.firebase.messaging.FirebaseMessagingService
import com.google.firebase.messaging.RemoteMessage
import com.jagan.wherewasi.WhereWasIApp
import com.jagan.wherewasi.send.AutoSend

// The one part of the app that Google may wake up. It is called for two things: a new address, and a message.
class PushService : FirebaseMessagingService() {
    // When the app has registered, and again whenever the ID changes.
    override fun onRegistered(installationId: String) {
        val address = (application as WhereWasIApp).pushAddress
        address.save(installationId)
        if (address.toTell() != null) AutoSend.soon(this)       // our server needs it too, as soon as there is internet
    }

    // Only while the app is open on the screen. While it isn't, Android shows the notification itself and never calls this.
    override fun onMessageReceived(message: RemoteMessage) {
        val said = message.notification ?: return
        Questions.show(this, message.messageId, said.title, said.body)
    }
}
