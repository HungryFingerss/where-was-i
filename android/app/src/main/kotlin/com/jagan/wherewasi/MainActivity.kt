package com.jagan.wherewasi

import android.Manifest.permission.ACCESS_BACKGROUND_LOCATION
import android.Manifest.permission.ACCESS_COARSE_LOCATION
import android.Manifest.permission.ACCESS_FINE_LOCATION
import android.Manifest.permission.POST_NOTIFICATIONS
import android.content.pm.PackageManager.PERMISSION_GRANTED
import android.content.Context
import android.content.Intent
import android.location.LocationManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts.RequestMultiplePermissions
import androidx.activity.result.contract.ActivityResultContracts.RequestPermission
import androidx.activity.viewModels
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.jagan.wherewasi.chat.ChatScreen
import com.jagan.wherewasi.chat.ChatViewModel
import com.jagan.wherewasi.record.KeepRecording
import com.jagan.wherewasi.record.RecorderService
import com.jagan.wherewasi.ui.theme.WhereWasITheme

// Opens the app, and asks for permission before the recorder starts.
class MainActivity : ComponentActivity() {
    private val home: HomeViewModel by viewModels()
    private val chat: ChatViewModel by viewModels()
    private var openChat by mutableIntStateOf(0)        // goes up each time I tap a question

    private val askPermission = registerForActivityResult(RequestMultiplePermissions()) { startRecording() }
    private val askAllTheTime = registerForActivityResult(RequestPermission()) { home.lookAtPermissions() }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            val homeState by home.state.collectAsStateWithLifecycle()
            val chatState by chat.state.collectAsStateWithLifecycle()
            WhereWasITheme {
                Screens(
                    openChat = openChat,
                    chat = { menu, status -> ChatScreen(homeState, chatState, menu, status, chat::type, chat::send) },
                    recording = { back ->
                        HomeScreen(
                            homeState, ::askThenStart, { RecorderService.stop(this) }, home::logIn, home::sendNow,
                            home::logOut, ::askForAllTheTime, back,
                        )
                    },
                )
            }
        }
    }

    // A question was tapped while the app was already open, maybe on the other screen.
    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        if (intent.action == OPEN_CHAT) openChat++
    }

    // The app is on the screen, so Android allows a start now, whatever stopped the recording before.
    override fun onResume() {
        super.onResume()
        home.lookAtPermissions()
        chat.refresh()
        if (KeepRecording.wanted(this) && !RecorderService.isRecording.value) startRecording()
    }

    // Android opens its own settings page for this one.
    private fun askForAllTheTime() {
        if (checkSelfPermission(ACCESS_FINE_LOCATION) == PERMISSION_GRANTED) askAllTheTime.launch(ACCESS_BACKGROUND_LOCATION)
        else home.say("Press Start recording first, and allow precise location")
    }

    private fun askThenStart() {
        val wanted = mutableListOf(ACCESS_FINE_LOCATION, ACCESS_COARSE_LOCATION)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) wanted += POST_NOTIFICATIONS
        // Android answers at once, without a popup, for anything already allowed.
        askPermission.launch(wanted.toTypedArray())
    }

    private fun startRecording() {
        val problem = when {
            checkSelfPermission(ACCESS_FINE_LOCATION) != PERMISSION_GRANTED ->
                "I need precise location. Allow it in Settings, Apps, Where Was I, Permissions."
            !getSystemService(LocationManager::class.java).isLocationEnabled ->
                "Location is switched off on this phone. Turn it on, then try again."
            else -> null
        }
        home.say(problem)
        if (problem == null) RecorderService.start(this)
    }

    companion object {
        private const val OPEN_CHAT = "com.jagan.wherewasi.OPEN_CHAT"

        // Brings the app that is already open to the front, instead of opening it a second time.
        fun chatIntent(context: Context): Intent = Intent(context, MainActivity::class.java).setAction(OPEN_CHAT)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
    }
}
