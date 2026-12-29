package com.jagan.wherewasi.push

import android.content.Context
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.util.UUID
import java.util.concurrent.TimeUnit

// Where Google delivers messages for this app on this phone: its Firebase Installation ID. Google can change it, for
// example after the app is installed again, so the newest one always replaces the old one.
// It also remembers what our server has been told, so it isn't told the same thing all day.
class PushAddress(context: Context, private val now: () -> Long = System::currentTimeMillis) {
    private val saved = context.getSharedPreferences("push", Context.MODE_PRIVATE)
    private val current = MutableStateFlow(saved.getString("id", null))
    val id: StateFlow<String?> = current.asStateFlow()

    // Our own name for this phone. Made once, so the server can tell "a new address" from "a new phone".
    val phoneId: String by lazy {
        saved.getString("phone", null) ?: UUID.randomUUID().toString().also { saved.edit().putString("phone", it).apply() }
    }

    fun save(id: String) {
        saved.edit().putString("id", id).apply()
        current.value = id
    }

    // New address, or most of a day has passed: then the server's "last seen" is due as well.
    fun toTell(): String? = id.value?.takeIf { it != saved.getString("told", null) || now() - saved.getLong("told_at", 0) !in 0..A_DAY }

    fun told(id: String) = saved.edit().putString("told", id).putLong("told_at", now()).apply()

    // For a new login: this phone may belong to someone else now, so the server has to hear it again.
    fun nobodyTold() = saved.edit().remove("told").remove("told_at").apply()

    private companion object {
        val A_DAY = TimeUnit.HOURS.toMillis(20)     // the daily job doesn't come to the minute
    }
}
