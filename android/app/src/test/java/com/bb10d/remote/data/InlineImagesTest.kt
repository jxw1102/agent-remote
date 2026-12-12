package com.bb10d.remote.data

import org.junit.Assert.*
import org.junit.Test

class InlineImagesTest {
    @Test fun localLinksAndRelativeImages() {
        assertEquals("/work/out/screen.png", linkedSessionImages("![Preview](./out/screen.png)", "/work").single().legacyPath)
        assertEquals("my shot.jpg", linkedSessionImages("![Preview](<file:///work/my%20shot.jpg>)", "/work").single().name)
    }
    @Test fun remoteUrlsAndCodeAreNotFetched() {
        assertTrue(linkedSessionImages("![Remote](https://other.example/a.png)", "/work").isEmpty())
        assertTrue(linkedSessionImages("```md\n![Example](/work/a.png)\n```", "/work").isEmpty())
        assertTrue(linkedSessionImages("![SVG](/work/a.svg)", "/work").isEmpty())
    }
    @Test fun repeatedLinksHaveOnePreview() {
        assertEquals(1, linkedSessionImages("![A](/work/a.png) [Again](/work/a.png)", "/work").size)
    }
}
