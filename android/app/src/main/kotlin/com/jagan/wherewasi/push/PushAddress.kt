package com.jagan.wherewasi.push

import android.content.Context
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

// Where Google delivers messages for this app on this phone: its Firebase Installation ID. Google can change it, for
// example after the app is installed again, so the newest one always replaces the old one.
class PushAddress(context: Context) {
    private val saved = context.getSharedPreferences("push", Context.MODE_PRIVATE)
    private val current = MutableStateFlow(saved.getString("id", null))
    val id: StateFlow<String?> = current.asStateFlow()

    fun save(id: String) {
        saved.edit().putString("id", id).apply()
        current.value = id
    }
}
