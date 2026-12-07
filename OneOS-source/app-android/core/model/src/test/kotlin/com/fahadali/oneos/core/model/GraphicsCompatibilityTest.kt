package com.fahadali.oneos.core.model

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class GraphicsCompatibilityTest {
    @Test fun matchesA05AndSpoofedCustomRom() {
        val stock = "samsung/a05mxx/a05m:15/AP3A.240905.015.A2/A055FXXSHDZF1:user/release-keys"
        assertTrue(GraphicsCompatibility.needsSafeEffects("SM-A055F", "", "", ""))
        assertTrue(GraphicsCompatibility.needsSafeEffects("SM-A055M", "generic", "", ""))
        assertTrue(GraphicsCompatibility.needsSafeEffects("Pixel", "a05m", "", ""))
        assertTrue(GraphicsCompatibility.needsSafeEffects("Pixel", "", "a05mxx", ""))
        assertTrue(GraphicsCompatibility.needsSafeEffects("Pixel", "generic", "generic", stock))
        assertFalse(GraphicsCompatibility.needsSafeEffects("SM-A065F", "a06", "a06", ""))
        assertFalse(GraphicsCompatibility.needsSafeEffects("SM-S938B", "pa3q", "pa3q", ""))
    }

    @Test fun safeCatalogueUsesClassicWithoutChangingPreference() {
        assertFalse(GraphicsCompatibility.useDrum(true, true))
        assertFalse(GraphicsCompatibility.useDrum(false, true))
        assertFalse(GraphicsCompatibility.useDrum(false, false))
        assertTrue(GraphicsCompatibility.useDrum(true, false))
    }
}
