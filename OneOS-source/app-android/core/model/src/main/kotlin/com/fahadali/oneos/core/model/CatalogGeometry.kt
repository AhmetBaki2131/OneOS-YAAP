package com.fahadali.oneos.core.model

/** Pure pixel geometry for the compact phone catalogue, after window insets. */
object CatalogGeometry {
    data class Size(val width: Int, val height: Int)

    fun compactCard(viewportWidth: Int, viewportHeight: Int, aspect: Float): Size {
        val width = viewportWidth.coerceAtLeast(1)
        val height = viewportHeight.coerceAtLeast(1)
        val w = minOf(width * .76f, height * .84f * aspect).toInt().coerceAtLeast(1)
        return Size(w, (w / aspect).toInt().coerceIn(1, height))
    }

    /** Keep the front face inside the safe viewport, leaving room for the back of the drum. */
    fun frontScale(viewportWidth: Float, viewportHeight: Float, cardWidth: Int, cardHeight: Int): Float =
        minOf(viewportWidth * .74f / cardWidth, viewportHeight * .82f / cardHeight)
            .coerceAtLeast(0f)
}
