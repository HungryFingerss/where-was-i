package com.jagan.wherewasi.push

import com.google.firebase.messaging.FirebaseMessagingService
import com.google.firebase.messaging.RemoteMessage
import com.jagan.wherewasi.WhereWasIApp
import kotlinx.coroutines.async
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeoutOrNull

// The one part of the app that Google may wake up. It is called for two things: a new address, and a message.
class PushService : FirebaseMessagingService() {
    // When the app has registered, and again whenever the ID changes.
    override fun onRegistered(installationId: String) {
        val address = (application as WhereWasIApp).pushAddress
        address.save(installationId)
        if (address.toTell() != null) TellServer.now(this)       // our server needs it too, as soon as there is internet
    }

    // The server sends only a number, so this is called every time, app open or not. We decide what to show: nothing at
    // all if I'm logged out, because the server may not have heard that yet (D46).
    override fun onMessageReceived(message: RemoteMessage) {
        val app = application as WhereWasIApp
        runBlocking { app.account.check() }         // this isn't the screen's thread, so it may wait
        if (app.account.loggedIn.value != true) return
        val text = message.data["text"] ?: message.data["message"]?.toLongOrNull()?.let { words(app, it, message.data["stop"]) }
        if (text == null) return
        Questions.show(this, message.data["which"], text)
        app.chat.news.tryEmit(Unit)
    }

    // The words come from our own server, so Google never sees where I was. Android gives us only a few seconds.
    private fun words(app: WhereWasIApp, id: Long, stop: String?): String = runBlocking {
        val asking = app.background.async { app.chat.wordsOf(id) }
        withTimeoutOrNull(PATIENCE_MS) { asking.await() } ?: "I have a question about stop $stop. It's in the chat."
    }

    private companion object {
        const val PATIENCE_MS = 8_000L
    }
}
