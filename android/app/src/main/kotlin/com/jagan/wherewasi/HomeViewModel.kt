package com.jagan.wherewasi

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.jagan.wherewasi.data.Point
import com.jagan.wherewasi.push.TellServer
import com.jagan.wherewasi.record.KeepRecording
import com.jagan.wherewasi.record.RecorderService
import com.jagan.wherewasi.send.AutoSend
import com.jagan.wherewasi.send.LogIn
import com.jagan.wherewasi.send.Sent
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch

data class HomeState(
    val recording: Boolean = false,
    val count: Int = 0,
    val latest: Point? = null,
    val waiting: Int = 0,
    val refused: Int = 0,
    val loggedIn: Boolean? = null,      // null: not looked yet
    val busy: Boolean = false,
    val message: String? = null,
    val pushId: String? = null,         // null: Google hasn't given one yet
    val startsAlone: Boolean = true,    // false: recording can't come back by itself after the phone closed the app
)

// Gathers what the screen shows, and does what its buttons ask.
class HomeViewModel(application: Application) : AndroidViewModel(application) {
    private val app = application as WhereWasIApp
    private val busy = MutableStateFlow(false)
    private val message = MutableStateFlow<String?>(null)
    private val startsAlone = MutableStateFlow(true)

    private val points = combine(
        app.database.points().count(), app.database.points().latest(),
        app.database.outbox().waiting(), app.database.outbox().refused(), app.pushAddress.id,
    ) { count, latest, waiting, refused, pushId ->
        HomeState(count = count, latest = latest, waiting = waiting, refused = refused, pushId = pushId)
    }

    val state = combine(points, RecorderService.isRecording, app.account.loggedIn, busy, message) {
            points, recording, loggedIn, busy, message ->
        points.copy(recording = recording, loggedIn = loggedIn, busy = busy, message = message)
    }.combine(startsAlone) { state, startsAlone -> state.copy(startsAlone = startsAlone)
    }.stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), HomeState())

    init {
        viewModelScope.launch { app.account.check() }
    }

    fun say(text: String?) { message.value = text }

    fun lookAtPermissions() { startsAlone.value = KeepRecording.mayStartAlone(app) }

    fun logIn(email: String, password: String) = whileBusy {
        when (app.account.logIn(email.trim(), password)) {
            LogIn.OK -> {
                app.pushAddress.nobodyTold()
                TellServer.now(app)
                AutoSend.soon(app)      // whatever waited for a login can go now
                "Logged in"
            }
            LogIn.WRONG -> "Wrong email or password"
            LogIn.NO_ANSWER -> "Couldn't reach the login service. Check the internet and try again"
        }
    }

    fun logOut() = whileBusy {
        app.addressBook.leave { app.account.logOut() }
        "Logged out. Points still waiting stay on this phone"
    }

    fun sendNow() = whileBusy {
        when (val result = app.sender.send()) {
            is Sent.Everything -> if (result.points == 0) "Nothing to send" else "Sent ${result.points} points"
            is Sent.TryLater -> "${result.why}. The points are still safe on this phone"
            Sent.LogInFirst -> "Please log in again"
        }
    }

    private fun whileBusy(work: suspend () -> String) {
        if (busy.value) return
        busy.value = true
        message.value = null
        viewModelScope.launch {
            try { message.value = work() } finally { busy.value = false }
        }
    }
}
