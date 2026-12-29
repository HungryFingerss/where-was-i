package com.jagan.wherewasi.push

import com.jagan.wherewasi.send.Hub
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import java.io.IOException

// Its one job: keep our server's address book right about this phone.
class AddressBook(private val hub: Hub, private val address: PushAddress) {
    private val oneAtATime = Mutex()        // so "here I am" can't slip in while I'm logging out

    // Tells the server our address, if there is something to tell. False means: try again later.
    suspend fun tell(): Boolean = oneAtATime.withLock {
        val id = address.toTell() ?: return@withLock true
        try {
            val answer = hub.post("/phone", Json.encodeToString(HereIAm(address.phoneId, id)))
                ?: return@withLock true     // logged out. Logging in starts this again
            if (answer.code == 200) address.told(id)
            answer.code == 200
        } catch (_: IOException) {
            false
        }
    }

    // Says goodbye while the login still works, and only then logs out. Without internet the server doesn't hear it, and
    // the phone logs out all the same.
    suspend fun leave(logOut: suspend () -> Unit) = oneAtATime.withLock {
        try {
            hub.post("/phone/off", Json.encodeToString(Goodbye(address.phoneId)))
        } catch (_: IOException) {
        }
        address.nobodyTold()
        logOut()
    }

    @Serializable private data class HereIAm(val id: String, val google_id: String)
    @Serializable private data class Goodbye(val id: String)
}
