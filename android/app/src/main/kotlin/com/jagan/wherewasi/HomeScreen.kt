package com.jagan.wherewasi

import android.content.ClipData
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.autofill.ContentType
import androidx.compose.ui.platform.ClipEntry
import androidx.compose.ui.platform.LocalClipboard
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.contentType
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import com.jagan.wherewasi.data.Point
import com.jagan.wherewasi.ui.theme.WhereWasITheme
import kotlinx.coroutines.launch
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter

// Recording, sending and the login. Only draws what it is given. Coordinates are never shown.
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun HomeScreen(
    state: HomeState,
    onStart: () -> Unit,
    onStop: () -> Unit,
    onLogIn: (String, String) -> Unit,
    onSend: () -> Unit,
    onLogOut: () -> Unit,
    onAllTheTime: () -> Unit,
    onBack: () -> Unit,
) {
    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("Recording") },
                navigationIcon = {
                    IconButton(onClick = onBack) { Icon(painterResource(R.drawable.ic_back), contentDescription = "Back to the chat") }
                },
            )
        },
    ) { edges ->
        Column(
            modifier = Modifier.fillMaxSize().padding(edges).imePadding()
                .verticalScroll(rememberScrollState()).padding(24.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Text(if (state.recording) "Recording" else "Not recording", style = MaterialTheme.typography.titleLarge)
            Text("Points saved: ${state.count}")
            if (state.latest != null) Text("Last point: ${describe(state.latest)}")
            Button(onClick = if (state.recording) onStop else onStart) {
                Text(if (state.recording) "Stop recording" else "Start recording")
            }
            if (!state.startsAlone) {
                Text("If your phone closes the app, recording can only start again by itself when location is allowed all the time.")
                OutlinedButton(onClick = onAllTheTime) { Text("Allow all the time") }
            }

            HorizontalDivider()
            Text("Waiting to be sent: ${state.waiting}")
            if (state.refused > 0) Text("Set aside, the server refused them: ${state.refused}")
            when (state.loggedIn) {
                true -> Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    OutlinedButton(onClick = onSend, enabled = !state.busy) {
                        Text(if (state.busy) "Sending..." else "Send now")
                    }
                    LogOutButton(state.busy, onLogOut)
                }
                false -> LogInForm(state.busy, onLogIn)
                null -> {}
            }
            if (state.message != null) Text(state.message, color = MaterialTheme.colorScheme.primary)

            HorizontalDivider()
            NotificationId(state.pushId)
        }
    }
}

// Only for testing: paste it on Firebase's page to send a message to this phone.
@Composable
private fun NotificationId(id: String?) {
    val clipboard = LocalClipboard.current
    val scope = rememberCoroutineScope()
    Text(if (id == null) "Notifications: waiting for an ID from Google" else "Notifications: ready")
    if (id != null) OutlinedButton(onClick = {
        scope.launch { clipboard.setClipEntry(ClipEntry(ClipData.newPlainText("Notification ID", id))) }
    }) { Text("Copy the ID") }
}

// Asks first, so a slip of the thumb can't log me out.
@Composable
private fun LogOutButton(busy: Boolean, onLogOut: () -> Unit) {
    var asking by remember { mutableStateOf(false) }
    TextButton(onClick = { asking = true }, enabled = !busy) { Text("Log out") }
    if (asking) AlertDialog(
        onDismissRequest = { asking = false },
        title = { Text("Log out?") },
        text = { Text("Recording goes on, but nothing is sent until you log in again.") },
        confirmButton = { TextButton(onClick = { asking = false; onLogOut() }) { Text("Log out") } },
        dismissButton = { TextButton(onClick = { asking = false }) { Text("Stay logged in") } },
    )
}

@Composable
private fun LogInForm(busy: Boolean, onLogIn: (String, String) -> Unit) {
    // Kept only while this form is on the screen. The password is never saved anywhere.
    var email by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    OutlinedTextField(
        value = email, onValueChange = { email = it }, label = { Text("Email") }, singleLine = true,
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email),
        modifier = Modifier.fillMaxWidth().semantics { contentType = ContentType.EmailAddress },
    )
    OutlinedTextField(
        value = password, onValueChange = { password = it }, label = { Text("Password") }, singleLine = true,
        visualTransformation = PasswordVisualTransformation(),
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
        modifier = Modifier.fillMaxWidth().semantics { contentType = ContentType.Password },
    )
    Button(onClick = { onLogIn(email, password) }, enabled = !busy && email.isNotBlank() && password.isNotEmpty()) {
        Text(if (busy) "Logging in..." else "Log in")
    }
}

private val clock = DateTimeFormatter.ofPattern("d MMM, h:mm:ss a")

fun describe(point: Point): String {
    val time = Instant.ofEpochMilli(point.time).atZone(ZoneId.systemDefault()).format(clock)
    return if (point.accuracyM == null) time else "$time, accurate to about ${point.accuracyM.toInt()} m"
}

private val example = HomeState(
    recording = true, count = 14, waiting = 14, loggedIn = false, startsAlone = false,
    latest = Point("1", 1_766_640_000_000, 0.0, 0.0, 12f, null, "fused", 80),
)

@Preview(showBackground = true)
@Composable
fun LoggedOutPreview() {
    WhereWasITheme { HomeScreen(example, {}, {}, { _, _ -> }, {}, {}, {}, {}) }
}

@Preview(showBackground = true)
@Composable
fun LoggedInPreview() {
    val state = example.copy(loggedIn = true, waiting = 0, message = "Sent 14 points", pushId = "made-up")
    WhereWasITheme { HomeScreen(state, {}, {}, { _, _ -> }, {}, {}, {}, {}) }
}
