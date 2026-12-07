package com.fahadali.oneos.core.model

/** A narrowly scoped UI compatibility policy; never modifies the host renderer or firmware. */
object GraphicsCompatibility {
    // Custom ROMs can spoof every product field. The A05's MediaTek platform
    // is also shared by other phones, so gate the optional GPU effects by SoC.
    private val affectedPlatform = Regex("(?i)(?:^|[^a-z0-9])mt676[89][a-z]{0,3}(?:$|[^a-z0-9])")

    fun needsSafeEffects(
        model: String, device: String, product: String, fingerprint: String,
        hardware: String = "", board: String = "", socModel: String = "",
    ): Boolean =
        model.startsWith("SM-A055", ignoreCase = true) ||
            device.startsWith("a05m", ignoreCase = true) ||
            product.startsWith("a05m", ignoreCase = true) ||
            fingerprint.contains("/a05m:", ignoreCase = true) ||
            listOf(hardware, board, socModel).any { affectedPlatform.containsMatchIn(it) }
}
