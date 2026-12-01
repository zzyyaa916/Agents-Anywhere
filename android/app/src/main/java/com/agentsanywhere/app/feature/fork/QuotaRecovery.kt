package com.agentsanywhere.app.feature.fork

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive

/** Reads the Server clock decision; an expired device timestamp never unlocks a session. */
suspend fun pollQuotaRecovery(
    read: suspend () -> Result<QuotaWait?>,
    observe: (QuotaWait?) -> Unit,
    recover: suspend () -> Boolean,
    failure: () -> Unit = {},
    intervalMillis: Long = 5000,
) {
    var wasLimited = false
    var recovered = false
    var pending = false
    while (currentCoroutineContext().isActive) {
        read().onSuccess { quota ->
            val ready = quota?.state in setOf("ready", "stopped", "resumed") || quota == null && (wasLimited || pending)
            observe(quota)
            if (ready && (!recovered || pending || quota?.recoveryPending == true)) {
                val refreshed = try { recover() } catch (cancelled: CancellationException) {
                    throw cancelled
                } catch (_: Exception) { failure(); false }
                pending = !refreshed || quota?.recoveryPending == true
                recovered = !pending
            }
            wasLimited = quota?.waiting() == true
            if (wasLimited) { recovered = false; pending = false }
        }.onFailure { failure() }
        delay(intervalMillis)
    }
}
