package com.jagan.wherewasi

import android.Manifest.permission.ACCESS_COARSE_LOCATION
import android.Manifest.permission.ACCESS_FINE_LOCATION
import android.Manifest.permission.POST_NOTIFICATIONS
import android.content.pm.PackageManager.PERMISSION_GRANTED
import android.location.LocationManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts.RequestMultiplePermissions
import androidx.activity.viewModels
import androidx.compose.runtime.getValue
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.jagan.wherewasi.record.RecorderService
import com.jagan.wherewasi.ui.theme.WhereWasITheme

// Opens the one screen, and asks for permission before the recorder starts.
class MainActivity : ComponentActivity() {
    private val home: HomeViewModel by viewModels()

    private val askPermission = registerForActivityResult(RequestMultiplePermissions()) { startRecording() }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            val state by home.state.collectAsStateWithLifecycle()
            WhereWasITheme {
                HomeScreen(
                    state, ::askThenStart, { RecorderService.stop(this) }, home::logIn, home::sendNow, home::logOut,
                )
            }
        }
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
}
