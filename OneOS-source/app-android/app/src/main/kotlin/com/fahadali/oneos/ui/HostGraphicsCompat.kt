package com.fahadali.oneos.ui

import android.os.Build
import com.fahadali.oneos.core.model.GraphicsCompatibility

/**
 * A05 compatibility for the app's own UI. Keep Android hardware acceleration,
 * but avoid optional offscreen blur, native fading masks and floating toolbar layers.
 */
internal object HostGraphicsCompat {
    val safeEffects = GraphicsCompatibility.needsSafeEffects(
        Build.MODEL, Build.DEVICE, Build.PRODUCT, Build.FINGERPRINT,
        Build.HARDWARE, Build.BOARD, Build.SOC_MODEL,
    )
}
