package com.jagan.wherewasi.chat

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.jagan.wherewasi.WhereWasIApp
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull
import java.time.Instant

data class ChatState(
    val messages: List<Message> = emptyList(),
    val draft: String = "",
    val thinking: Boolean = false,
    val problem: String? = null,
)

// Keeps the chat on the screen, and sends what I type.
class ChatViewModel(application: Application) : AndroidViewModel(application) {
    private val app = application as WhereWasIApp
    private val now = MutableStateFlow(ChatState())
    val state: StateFlow<ChatState> = now.asStateFlow()

    init {
        viewModelScope.launch {
            app.account.loggedIn.collect { loggedIn ->
                if (loggedIn == true) load()
                if (loggedIn == false) now.value = ChatState(draft = now.value.draft)     // logged out: nothing stays visible
            }
        }
        viewModelScope.launch { app.chat.news.collect { refresh() } }
    }

    fun type(text: String) = now.update { it.copy(draft = text.take(LONGEST)) }

    fun send() {
        val words = now.value.draft.trim()
        if (words.isEmpty() || now.value.thinking) return
        val mine = Message(true, words, Instant.now())
        now.update { it.copy(messages = it.messages + mine, draft = "", thinking = true, problem = null) }
        viewModelScope.launch {
            // First the points that are still waiting, so "where was I ten minutes ago?" works. But a slow or missing
            // connection must not hold up the question for long: after that the sending just goes on by itself.
            val sending = app.background.launch { app.sender.send() }
            withTimeoutOrNull(POINTS_FIRST_MS) { sending.join() }
            when (val got = app.chat.ask(words)) {
                is Got.It -> now.update {
                    it.copy(messages = it.messages + Message(false, got.value, Instant.now()), thinking = false)
                }
                is Got.TryLater -> giveBack(mine, got.why)
                Got.LogInFirst -> giveBack(mine, "Please log in first")
            }
        }
    }

    // Not answered: put my words back in the box, so I don't have to type them again.
    private fun giveBack(mine: Message, why: String) = now.update {
        it.copy(messages = it.messages - mine, draft = it.draft.ifEmpty { mine.text }, thinking = false, problem = why)
    }

    // The chat lives on the server, and the agent can speak first. So look again whenever the app is opened.
    fun refresh() {
        if (app.account.loggedIn.value == true) viewModelScope.launch { load() }
    }

    private suspend fun load() {
        val before = now.value.messages
        val got = app.chat.soFar()
        now.update {
            when {
                it.thinking || it.messages !== before -> it     // I said something in the meantime: that is newer
                got is Got.It -> it.copy(messages = got.value, problem = null)
                got is Got.TryLater && before.isEmpty() -> it.copy(problem = got.why)
                else -> it
            }
        }
    }

    private companion object {
        const val LONGEST = 2000                // the server takes no more
        const val POINTS_FIRST_MS = 10_000L
    }
}
