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

    @Test fun matchesHardwareEvenWhenAllProductIdentifiersAreSpoofed() {
        assertTrue(GraphicsCompatibility.needsSafeEffects("Pixel", "generic", "generic", "", hardware = "mt6768"))
        assertTrue(GraphicsCompatibility.needsSafeEffects("Pixel", "generic", "generic", "", board = "MT6769"))
        assertTrue(GraphicsCompatibility.needsSafeEffects("Pixel", "generic", "generic", "", socModel = "MT6769V/CZ"))
        assertTrue(GraphicsCompatibility.needsSafeEffects("SM-A065F", "a06", "a06", "", hardware = "mt6768"))
        assertFalse(GraphicsCompatibility.needsSafeEffects("Pixel", "generic", "generic", "", socModel = "MT67680"))
        assertFalse(GraphicsCompatibility.needsSafeEffects("Pixel", "generic", "generic", "", hardware = "mt6785"))
        assertFalse(GraphicsCompatibility.needsSafeEffects("SM-S938B", "pa3q", "pa3q", "", socModel = "SM8750"))
    }
}
