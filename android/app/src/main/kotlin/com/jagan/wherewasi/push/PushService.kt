package com.jagan.wherewasi.push

import com.google.firebase.messaging.FirebaseMessagingService
import com.google.firebase.messaging.RemoteMessage
import com.jagan.wherewasi.WhereWasIApp
import kotlinx.coroutines.runBlocking

// The one part of the app that Google may wake up. It is called for two things: a new address, and a message.
class PushService : FirebaseMessagingService() {
    // When the app has registered, and again whenever the ID changes.
    override fun onRegistered(installationId: String) {
        val address = (application as WhereWasIApp).pushAddress
        address.save(installationId)
        if (address.toTell() != null) TellServer.now(this)       // our server needs it too, as soon as there is internet
    }

    // The server sends only the information, so this is called every time, app open or not. We decide what to show:
    // nothing at all if I'm logged out, because the server may not have heard that yet (D46).
    override fun onMessageReceived(message: RemoteMessage) {
        val text = message.data["text"] ?: return
        val account = (application as WhereWasIApp).account
        runBlocking { account.check() }         // this isn't the screen's thread, so it may wait
        if (account.loggedIn.value != true) return
        Questions.show(this, message.data["which"], message.data["title"], text)
    }
}
