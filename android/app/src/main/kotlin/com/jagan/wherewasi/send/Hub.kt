package com.jagan.wherewasi.send

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.IOException

class Answer(val code: Int, val text: String)

// Its one job: one request to our server, with a working ticket. Returns null when a new login is needed.
// Throws IOException when the server can't be reached: that is "later".
class Hub(private val http: OkHttpClient, private val serverUrl: String, private val account: Account) {
    suspend fun post(path: String, json: String): Answer? = call(path, json.toRequestBody(Account.JSON_TYPE))

    suspend fun get(path: String): Answer? = call(path, null)

    private suspend fun call(path: String, body: RequestBody?): Answer? {
        val ticket = account.ticket() ?: return null
        val answer = once(path, body, ticket)
        if (answer.code != 401) return answer
        val fresh = account.ticket(refused = ticket) ?: return null     // the ticket was refused: swap it and try once more
        return once(path, body, fresh)
    }

    private suspend fun once(path: String, body: RequestBody?, ticket: String): Answer = withContext(Dispatchers.IO) {
        val request = Request.Builder().url("$serverUrl$path").header("Authorization", "Bearer $ticket")
        if (body == null) request.get() else request.post(body)
        http.newCall(request.build()).execute().use { Answer(it.code, it.body.string()) }
    }
}
