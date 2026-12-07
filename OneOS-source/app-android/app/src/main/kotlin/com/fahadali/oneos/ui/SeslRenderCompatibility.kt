package com.fahadali.oneos.ui

import android.os.Build

/** Effects with separate fallbacks for the A05 Android 17 rendering stack. */
internal object SeslRenderCompatibility {
    private val affectedHost = Build.VERSION.SDK_INT == 37 &&
        (Build.DEVICE.equals("a05m", ignoreCase = true) ||
            Build.MODEL.substringBefore('/').uppercase() in setOf("SM-A055F", "SM-A055M"))

    val fadingEdgesEnabled: Boolean get() = !affectedHost
    val floatingToolbarEnabled: Boolean get() = !affectedHost
    val renderEffectBlurEnabled: Boolean get() = !affectedHost
}
