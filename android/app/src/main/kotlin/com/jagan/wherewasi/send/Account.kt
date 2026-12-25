package com.jagan.wherewasi.send

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.serialization.SerialName
import kotlinx.serialization.SerializationException
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.IOException

enum class LogIn { OK, WRONG, NO_ANSWER }

// Its one job: hold a working ticket. It logs in once and swaps the ticket when it runs out, so I stay logged in until I
// log out myself. The password goes to the login service and is never saved.
class Account(
    private val http: OkHttpClient,
    private val loginUrl: String,
    private val publishableKey: String,
    private val store: TokenStore,
    private val now: () -> Long = System::currentTimeMillis,
) {
    private val oneAtATime = Mutex()        // a refresh token works once, so two swaps must never overlap
    private val state = MutableStateFlow<Boolean?>(null)
    val loggedIn: StateFlow<Boolean?> = state.asStateFlow()     // null: not looked yet

    suspend fun check() = oneAtATime.withLock {
        withContext(Dispatchers.IO) {
            state.value = try { store.load() != null } catch (_: IOException) { true }     // there, just not readable now
        }
    }

    suspend fun logIn(email: String, password: String): LogIn = oneAtATime.withLock {
        try {
            if (ask("password", mapOf("email" to email, "password" to password)) != null) LogIn.OK else LogIn.WRONG
        } catch (_: IOException) {
            LogIn.NO_ANSWER
        }
    }

    // A ticket that should work, or null if a new login is needed. `refused` is one the server just said no to.
    // Throws IOException when the login service can't be reached: that is "later", not "logged out".
    suspend fun ticket(refused: String? = null): String? = oneAtATime.withLock {
        val saved = withContext(Dispatchers.IO) { store.load() }
        when {
            saved == null -> { state.value = false; null }
            saved.access != refused && saved.accessEndsAt - now() > SPARE_MS -> saved.access
            else -> ask("refresh_token", mapOf("refresh_token" to saved.refresh)) ?: run { forget(); null }
        }
    }

    // The phone forgets the login even with no internet. If there is internet, the login service forgets it too.
    suspend fun logOut() = oneAtATime.withLock {
        withContext(Dispatchers.IO) {
            try {
                store.load()?.let { tokens ->
                    val request = Request.Builder()
                        .url("$loginUrl/auth/v1/logout?scope=local")
                        .header("apikey", publishableKey)
                        .header("Authorization", "Bearer ${tokens.access}")
                        .post("".toRequestBody(JSON_TYPE))
                        .build()
                    http.newCall(request).execute().close()
                }
            } catch (_: IOException) {
            }
        }
        forget()
    }

    private suspend fun forget() = withContext(Dispatchers.IO) { store.clear(); state.value = false }

    // Returns the new ticket, or null if the login service says this login or password is really no good.
    // Any other trouble is "later": a broken service, a wrong app key or a full queue must never log me out.
    private suspend fun ask(how: String, body: Map<String, String>): String? = withContext(Dispatchers.IO) {
        val request = Request.Builder()
            .url("$loginUrl/auth/v1/token?grant_type=$how")
            .header("apikey", publishableKey)
            .post(Json.encodeToString(body).toRequestBody(JSON_TYPE))
            .build()
        http.newCall(request).execute().use { answer ->
            val text = answer.body.string()
            if (!answer.isSuccessful) {
                if (reason(text) in REALLY_NO) return@withContext null
                throw IOException("the login service answered ${answer.code}")
            }
            val new = try {
                relaxed.decodeFromString<Reply>(text)
            } catch (problem: SerializationException) {
                throw IOException("the login service gave an answer I can't read", problem)
            }
            // Saved before anyone can use it: each refresh token works once, and using an old one again ends the login.
            store.save(Tokens(new.access, new.refresh, now() + new.seconds * 1000))
            state.value = true
            new.access
        }
    }

    private fun reason(text: String): String? = try {
        relaxed.decodeFromString<Refusal>(text).code
    } catch (_: SerializationException) {
        null
    }

    @Serializable private data class Refusal(@SerialName("error_code") val code: String? = null)

    @Serializable
    private data class Reply(
        @SerialName("access_token") val access: String,
        @SerialName("refresh_token") val refresh: String,
        @SerialName("expires_in") val seconds: Long,
    )

    companion object {
        val JSON_TYPE = "application/json".toMediaType()
        val relaxed = Json { ignoreUnknownKeys = true }
        private const val SPARE_MS = 60_000L

        // supabase.com/docs/guides/auth/debugging/error-codes
        private val REALLY_NO = setOf(
            "invalid_credentials", "refresh_token_not_found", "refresh_token_already_used",
            "session_not_found", "session_expired", "user_not_found", "user_banned",
        )
    }
}
