package com.jagan.wherewasi.data

import androidx.room.Dao
import androidx.room.Entity
import androidx.room.PrimaryKey
import androidx.room.Query
import kotlinx.coroutines.flow.Flow

// The outbox: the ids of points the server hasn't confirmed yet. The points themselves are never touched.
@Entity(tableName = "outbox")
data class Waiting(
    @PrimaryKey val pointId: String,
    val refused: String? = null,    // why the server said this point is wrong. It is set aside, not thrown away
)

@Dao
interface OutboxDao {
    @Query(
        "SELECT points.* FROM points JOIN outbox ON outbox.pointId = points.id " +
            "WHERE outbox.refused IS NULL ORDER BY points.time LIMIT :most"
    )
    suspend fun oldest(most: Int): List<Point>

    // Only called with ids the server has confirmed.
    @Query("DELETE FROM outbox WHERE pointId IN (:ids)")
    suspend fun arrived(ids: List<String>)

    @Query("UPDATE outbox SET refused = :why WHERE pointId = :id")
    suspend fun setAside(id: String, why: String)

    @Query("SELECT COUNT(*) FROM outbox WHERE refused IS NULL")
    fun waiting(): Flow<Int>

    @Query("SELECT COUNT(*) FROM outbox WHERE refused IS NULL")
    suspend fun waitingNow(): Int

    @Query("SELECT COUNT(*) FROM outbox WHERE refused IS NOT NULL")
    fun refused(): Flow<Int>
}
