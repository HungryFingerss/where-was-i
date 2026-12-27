package com.jagan.wherewasi

import android.app.Application
import androidx.room.Room
import com.jagan.wherewasi.chat.Chat
import com.jagan.wherewasi.data.PhoneDatabase
import com.jagan.wherewasi.send.Account
import com.jagan.wherewasi.send.AutoSend
import com.jagan.wherewasi.send.Hub
import com.jagan.wherewasi.send.LockedTokenStore
import com.jagan.wherewasi.send.Sender
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import okhttp3.OkHttpClient
import java.util.concurrent.TimeUnit

// Things the whole app shares. They live as long as the app does.
class WhereWasIApp : Application() {
    val database by lazy {
        Room.databaseBuilder(this, PhoneDatabase::class.java, "where-was-i.db")
            .addMigrations(PhoneDatabase.ADD_OUTBOX)
            .build()
    }

    private val http by lazy {
        // The server updates the stops, or thinks, before it answers. So give it time.
        OkHttpClient.Builder().readTimeout(60, TimeUnit.SECONDS).build()
    }

    val account by lazy {
        Account(http, BuildConfig.SUPABASE_URL, BuildConfig.SUPABASE_PUBLISHABLE_KEY, LockedTokenStore(this))
    }

    private val hub by lazy { Hub(http, BuildConfig.SERVER_URL, account) }

    val sender by lazy { Sender(hub, database.outbox()) }

    val chat by lazy { Chat(hub) }

    override fun onCreate() {
        super.onCreate()
        AutoSend.everyFifteenMinutes(this)
    }

    // Saving runs here, so stopping the recorder can't cancel a point that is half saved.
    val background = CoroutineScope(SupervisorJob() + Dispatchers.IO)
}
