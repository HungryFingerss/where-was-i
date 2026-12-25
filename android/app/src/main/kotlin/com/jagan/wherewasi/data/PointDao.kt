package com.jagan.wherewasi.data

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.Query
import androidx.room.Transaction
import kotlinx.coroutines.flow.Flow

// The only door to the points table. There is no update and no delete on purpose.
@Dao
interface PointDao {
    // Both or neither: a saved point can never be missing from the outbox.
    @Transaction
    suspend fun add(point: Point) {
        insert(point)
        insert(Waiting(point.id))
    }

    @Insert
    suspend fun insert(point: Point)

    @Insert
    suspend fun insert(waiting: Waiting)

    @Query("SELECT COUNT(*) FROM points")
    fun count(): Flow<Int>

    @Query("SELECT * FROM points ORDER BY time DESC LIMIT 1")
    fun latest(): Flow<Point?>
}
