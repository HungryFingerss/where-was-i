package com.jagan.wherewasi.chat

import android.content.res.Configuration
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilledIconButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import com.jagan.wherewasi.HomeState
import com.jagan.wherewasi.R
import com.jagan.wherewasi.ui.theme.WhereWasITheme
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter

// The first screen: the chat, with a thin line on top that says how the recording is going. Only draws what it is given.
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ChatScreen(
    home: HomeState,
    chat: ChatState,
    onMenu: () -> Unit,
    onStatus: () -> Unit,
    onType: (String) -> Unit,
    onSend: () -> Unit,
) {
    Scaffold(
        topBar = {
            TopAppBar(
                title = {
                    Column {
                        Text("Where Was I", style = MaterialTheme.typography.titleLarge)
                        StatusLine(home, onStatus)
                    }
                },
                navigationIcon = {
                    IconButton(onClick = onMenu) { Icon(painterResource(R.drawable.ic_menu), contentDescription = "Menu") }
                },
            )
        },
    ) { edges ->
        Column(Modifier.fillMaxSize().padding(top = edges.calculateTopPadding()).navigationBarsPadding().imePadding()) {
            Messages(chat, Modifier.weight(1f))
            if (chat.problem != null) {
                Text(chat.problem, Modifier.padding(horizontal = 16.dp), color = MaterialTheme.colorScheme.error)
            }
            if (home.loggedIn == false) {
                Button(onClick = onStatus, modifier = Modifier.fillMaxWidth().padding(16.dp)) { Text("Log in to talk") }
            } else {
                TypingRow(chat, onType, onSend)
            }
        }
    }
}

@Composable
private fun StatusLine(home: HomeState, onClick: () -> Unit) {
    val sent = if (home.waiting == 0) "all sent" else "${home.waiting} waiting to be sent"
    Text(
        text = if (home.recording) "Recording, $sent" else "Not recording. Tap to start",
        modifier = Modifier.clickable(onClick = onClick),
        style = MaterialTheme.typography.bodySmall,
        color = if (home.recording) MaterialTheme.colorScheme.onSurfaceVariant else MaterialTheme.colorScheme.error,
    )
}

@Composable
private fun Messages(chat: ChatState, modifier: Modifier) {
    val list = rememberLazyListState()
    LaunchedEffect(chat.messages.lastOrNull(), chat.thinking) { list.scrollToItem(0) }
    // Upside down, so the newest message is always at the bottom, also when the keyboard opens.
    LazyColumn(modifier.fillMaxWidth().padding(horizontal = 16.dp), list, reverseLayout = true,
        verticalArrangement = Arrangement.spacedBy(8.dp, Alignment.Bottom)) {
        if (chat.thinking) item { Bubble(mine = false, text = "...", time = null) }
        items(chat.messages.asReversed()) { Bubble(it.mine, it.text, time(it.at)) }
        if (chat.messages.isEmpty() && !chat.thinking) item {
            Text(
                "Ask me where you were, or just talk.\nFor example: Where was I yesterday at 6 pm?",
                Modifier.fillMaxWidth().padding(vertical = 32.dp),
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

@Composable
private fun Bubble(mine: Boolean, text: String, time: String?) {
    val colors = MaterialTheme.colorScheme
    Box(Modifier.fillMaxWidth(), contentAlignment = if (mine) Alignment.CenterEnd else Alignment.CenterStart) {
        Column(
            Modifier.widthIn(max = 320.dp)
                .background(if (mine) colors.primary else colors.surfaceContainerHighest, RoundedCornerShape(18.dp))
                .padding(horizontal = 14.dp, vertical = 10.dp),
        ) {
            val ink = if (mine) colors.onPrimary else colors.onSurface
            SelectionContainer { Text(text, color = ink) }
            if (time != null) Text(time, color = ink.copy(alpha = 0.7f), style = MaterialTheme.typography.labelSmall)
        }
    }
}

@Composable
private fun TypingRow(chat: ChatState, onType: (String) -> Unit, onSend: () -> Unit) {
    Row(Modifier.fillMaxWidth().padding(12.dp), Arrangement.spacedBy(8.dp), Alignment.CenterVertically) {
        OutlinedTextField(
            value = chat.draft, onValueChange = onType, modifier = Modifier.weight(1f),
            placeholder = { Text("Where was I...") }, maxLines = 5, shape = RoundedCornerShape(24.dp),
            keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences),
        )
        FilledIconButton(onClick = onSend, enabled = chat.draft.isNotBlank() && !chat.thinking) {
            Icon(painterResource(R.drawable.ic_send), contentDescription = "Send")
        }
    }
}

private val clock = DateTimeFormatter.ofPattern("h:mm a")
private val dayAndClock = DateTimeFormatter.ofPattern("d MMM, h:mm a")

fun time(at: Instant, now: Instant = Instant.now(), zone: ZoneId = ZoneId.systemDefault()): String {
    val then = at.atZone(zone)
    return then.format(if (then.toLocalDate() == now.atZone(zone).toLocalDate()) clock else dayAndClock)
}

private val someChat = ChatState(
    listOf(
        Message(true, "Where was I yesterday at 7 pm?", Instant.ofEpochSecond(1_766_640_000)),
        Message(false, "On Friday the 25th at 7 pm you were at a place I don't have a name for yet, stop 4, about 300 metres " +
            "from home. The map's guess is Tall Tree. What was it?", Instant.ofEpochSecond(1_766_640_010)),
        Message(true, "That was Tea Corner, my favourite", Instant.ofEpochSecond(1_766_640_060)),
    ),
    thinking = true,
)

@Preview(showBackground = true, uiMode = Configuration.UI_MODE_NIGHT_YES)
@Composable
fun ChatPreview() = WhereWasITheme {
    ChatScreen(HomeState(recording = true, loggedIn = true), someChat, {}, {}, {}, {})
}

@Preview(showBackground = true)
@Composable
fun EmptyChatPreview() = WhereWasITheme {
    ChatScreen(HomeState(recording = false, loggedIn = false), ChatState(), {}, {}, {}, {})
}
