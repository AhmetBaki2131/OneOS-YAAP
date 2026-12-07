package com.fahadali.oneos.core.model

/** A narrowly scoped UI compatibility policy; never modifies the host renderer or firmware. */
object GraphicsCompatibility {
    fun needsSafeEffects(model: String, device: String, product: String, fingerprint: String): Boolean =
        model.startsWith("SM-A055", ignoreCase = true) ||
            device.startsWith("a05m", ignoreCase = true) ||
            product.startsWith("a05m", ignoreCase = true) ||
            fingerprint.contains("/a05m:", ignoreCase = true)

    fun useDrum(requested: Boolean, safeEffects: Boolean): Boolean = requested && !safeEffects
}
