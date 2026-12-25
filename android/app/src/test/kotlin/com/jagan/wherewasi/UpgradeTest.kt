package com.jagan.wherewasi

import android.content.Context
import android.database.sqlite.SQLiteDatabase
import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import com.jagan.wherewasi.data.PhoneDatabase
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import java.io.File

@RunWith(RobolectricTestRunner::class)
class UpgradeTest {
    private val context = ApplicationProvider.getApplicationContext<Context>()

    // Builds the old database exactly as version 1 of the app did, from the description Room saved.
    private fun oldPhone(points: Int) {
        val shape = Json.parseToJsonElement(
            File("schemas/com.jagan.wherewasi.data.PhoneDatabase/1.json").readText()
        ).jsonObject["database"]!!.jsonObject
        val file = context.getDatabasePath("upgrade.db").apply { parentFile!!.mkdirs() }
        SQLiteDatabase.openOrCreateDatabase(file, null).use { old ->
            for (table in shape["entities"]!!.jsonArray.map { it.jsonObject }) {
                val name = table["tableName"]!!.jsonPrimitive.content
                val steps = listOf(table["createSql"]!!) + table["indices"]!!.jsonArray.map { it.jsonObject["createSql"]!! }
                steps.forEach { old.execSQL(it.jsonPrimitive.content.replace("\${TABLE_NAME}", name)) }
            }
            shape["setupQueries"]!!.jsonArray.forEach { old.execSQL(it.jsonPrimitive.content) }
            repeat(points) {
                old.execSQL("INSERT INTO points (id, time, lat, lon, provider) VALUES ('p$it', $it, 1.5, 2.5, 'fused')")
            }
            old.version = 1
        }
    }

    @Test fun `points recorded before the outbox existed are kept, and all wait to be sent`() = runBlocking {
        oldPhone(points = 49)
        // Room checks every table and column when it opens, and fails if the upgrade got the shape wrong.
        val new = Room.databaseBuilder(context, PhoneDatabase::class.java, "upgrade.db")
            .addMigrations(PhoneDatabase.ADD_OUTBOX).build()
        assertEquals(49, new.points().count().first())
        assertEquals(49, new.outbox().waiting().first())
        assertEquals("p0", new.outbox().oldest(1).single().id)
        new.close()
    }
}
