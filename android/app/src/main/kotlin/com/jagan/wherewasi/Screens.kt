package com.jagan.wherewasi

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.DrawerValue
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalDrawerSheet
import androidx.compose.material3.ModalNavigationDrawer
import androidx.compose.material3.NavigationDrawerItem
import androidx.compose.material3.Text
import androidx.compose.material3.rememberDrawerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch

private enum class Where(val label: String) { CHAT("Chat"), RECORDING("Recording and login") }

// Which screen is open. The app starts on the chat; the three lines open a menu with the rest.
@Composable
fun Screens(openChat: Int, chat: @Composable (menu: () -> Unit, status: () -> Unit) -> Unit, recording: @Composable (back: () -> Unit) -> Unit) {
    var where by rememberSaveable { mutableStateOf(Where.CHAT) }
    val drawer = rememberDrawerState(DrawerValue.Closed)
    val scope = rememberCoroutineScope()
    LaunchedEffect(openChat) {
        if (openChat > 0) { where = Where.CHAT; drawer.close() }
    }

    ModalNavigationDrawer(
        drawerState = drawer,
        drawerContent = {
            ModalDrawerSheet {
                Column(Modifier.padding(12.dp)) {
                    Text("Where Was I", Modifier.padding(16.dp), style = MaterialTheme.typography.titleLarge)
                    Where.entries.forEach { one ->
                        NavigationDrawerItem(label = { Text(one.label) }, selected = where == one, onClick = {
                            where = one
                            scope.launch { drawer.close() }
                        })
                    }
                }
            }
        },
    ) {
        when (where) {
            Where.CHAT -> chat({ scope.launch { drawer.open() } }, { where = Where.RECORDING })
            Where.RECORDING -> recording { where = Where.CHAT }
        }
    }
    // The phone's own back button: first close the menu, then go back to the chat, then leave the app.
    BackHandler(enabled = where != Where.CHAT) { where = Where.CHAT }
    BackHandler(enabled = drawer.isOpen) { scope.launch { drawer.close() } }
}
