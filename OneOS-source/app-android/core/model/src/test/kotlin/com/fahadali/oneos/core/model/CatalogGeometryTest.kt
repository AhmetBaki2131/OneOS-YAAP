package com.fahadali.oneos.core.model

import org.junit.Assert.assertTrue
import org.junit.Test

class CatalogGeometryTest {
    @Test fun compactCardsFitDifferentPhoneWindows() {
        val aspect = 730f / 1464f
        for ((w, h) in listOf(720 to 1380, 720 to 1260, 1080 to 1950, 480 to 820,
            1600 to 540, 320 to 260, 1 to 1)) {
            val size = CatalogGeometry.compactCard(w, h, aspect)
            assertTrue(size.width in 1..w)
            assertTrue(size.height in 1..h)
            val scale = CatalogGeometry.frontScale(w.toFloat(), h.toFloat(), size.width, size.height)
            val frontW = size.width * scale
            val frontH = size.height * scale
            assertTrue(frontW <= w * .74f + .01f)
            assertTrue(frontH <= h * .82f + .01f)
            // The front face is offset only 3% of its own height below centre.
            assertTrue(h / 2f - frontH * .47f >= 0)
            assertTrue(h / 2f + frontH * .53f <= h)
        }
    }

    @Test fun a05PortraitUsesAvailableWidthInsteadOfAnOversizedDrum() {
        val size = CatalogGeometry.compactCard(720, 1380, 730f / 1464f)
        val scale = CatalogGeometry.frontScale(720f, 1380f, size.width, size.height)
        assertTrue(size.width * scale in 520f..534f)
        assertTrue(size.height * scale < 1132f)
    }
}
