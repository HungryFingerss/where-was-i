package com.jagan.wherewasi.data

import androidx.room.Database
import androidx.room.RoomDatabase
import androidx.room.migration.Migration
import androidx.sqlite.db.SupportSQLiteDatabase

@Database(entities = [Point::class, Waiting::class], version = 2)
abstract class PhoneDatabase : RoomDatabase() {
    abstract fun points(): PointDao
    abstract fun outbox(): OutboxDao

    companion object {
        // Version 2 adds the outbox. Every point recorded before it existed still has to be sent.
        val ADD_OUTBOX = object : Migration(1, 2) {
            override fun migrate(db: SupportSQLiteDatabase) {
                db.execSQL("CREATE TABLE IF NOT EXISTS `outbox` (`pointId` TEXT NOT NULL, `refused` TEXT, PRIMARY KEY(`pointId`))")
                db.execSQL("INSERT INTO outbox (pointId) SELECT id FROM points")
            }
        }
    }
}
