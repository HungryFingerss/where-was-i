package com.jagan.wherewasi.send

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyPermanentlyInvalidatedException
import android.security.keystore.KeyProperties
import android.util.Base64
import android.util.Log
import androidx.core.content.edit
import kotlinx.serialization.Serializable
import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json
import java.io.IOException
import java.security.KeyStore
import javax.crypto.AEADBadTagException
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

@Serializable
data class Tokens(
    val access: String,         // the ticket: shown to the server, works for about an hour
    val refresh: String,        // swapped for a new ticket when the old one runs out
    val accessEndsAt: Long,     // milliseconds since 1970
)

// load and save throw IOException when the phone can't do it right now. null means there is no login to load.
interface TokenStore {
    fun load(): Tokens?
    fun save(tokens: Tokens)
    fun clear()
}

// Keeps the tokens locked with a key that lives in the phone's secure hardware and can't be copied out.
class LockedTokenStore(context: Context) : TokenStore {
    private val file = context.getSharedPreferences("login", Context.MODE_PRIVATE)

    override fun load(): Tokens? {
        val saved = file.getString(NAME, null) ?: return null
        return try {
            val bytes = Base64.decode(saved, Base64.NO_WRAP)
            val cipher = Cipher.getInstance(LOCK)
            cipher.init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, bytes, 0, IV_BYTES))
            Json.decodeFromString<Tokens>(cipher.doFinal(bytes, IV_BYTES, bytes.size - IV_BYTES).decodeToString())
        } catch (problem: Exception) {
            Log.e("TokenStore", "Saved login can't be read", problem)
            when (problem) {
                // The key is gone or the file is broken. Only a new login fixes that.
                is AEADBadTagException, is KeyPermanentlyInvalidatedException,
                is SerializationException, is IllegalArgumentException -> null
                // The secure hardware is busy, for example. Keep the login and try later.
                else -> throw IOException("the saved login can't be opened right now", problem)
            }
        }
    }

    override fun save(tokens: Tokens) {
        val bytes = try {
            val cipher = Cipher.getInstance(LOCK)
            cipher.init(Cipher.ENCRYPT_MODE, key())
            cipher.iv + cipher.doFinal(Json.encodeToString(tokens).encodeToByteArray())
        } catch (problem: Exception) {
            throw IOException("the login can't be locked away right now", problem)
        }
        file.edit(commit = true) { putString(NAME, Base64.encodeToString(bytes, Base64.NO_WRAP)) }
    }

    override fun clear() = file.edit(commit = true) { remove(NAME) }

    private fun key(): SecretKey {
        val keys = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (keys.getKey(NAME, null) as SecretKey?)?.let { return it }
        val maker = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        maker.init(
            KeyGenParameterSpec.Builder(NAME, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .build()
        )
        return maker.generateKey()
    }

    private companion object {
        const val NAME = "tokens"
        const val LOCK = "AES/GCM/NoPadding"
        const val IV_BYTES = 12
    }
}
