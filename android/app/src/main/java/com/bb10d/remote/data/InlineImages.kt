package com.bb10d.remote.data

import java.io.File
import java.net.URLDecoder

/** Linked images from daemon 2.20–2.28, fetched using its authenticated file API. */
fun linkedSessionImages(text: String, cwd: String): List<SessionImageDto> {
    val clean = text.replace(Regex("```[^\\n]*\\n[\\s\\S]*?```|~~~[^\\n]*\\n[\\s\\S]*?~~~"), "")
    val links = Regex("""!?\[([^\]\n]*)\]\(\s*(<[^>]+>|[^)\n]+)\s*\)""")
    return links.findAll(clean).mapNotNull { match ->
        val raw = match.groupValues[2].let {
            if (it.startsWith("<")) it.substringBeforeLast('>').drop(1) else it.replace(Regex("\\s+[\"'].*$"), "")
        }
        var path = runCatching { URLDecoder.decode(raw.replace("+", "%2B"), "UTF-8") }.getOrNull() ?: return@mapNotNull null
        path = path.removePrefix("sandbox:").removePrefix("file://").replace(Regex("(?:#L\\d+(?:-L?\\d+)?|:\\d+(?::\\d+)?)$"), "")
        if (path.contains("://") || path.startsWith("//") || !Regex("\\.(png|jpe?g|gif|webp|bmp)$", RegexOption.IGNORE_CASE).containsMatchIn(path)) return@mapNotNull null
        if (!path.startsWith('/')) {
            if (cwd.isBlank()) return@mapNotNull null
            path = File(cwd, path).normalize().path
        }
        val mime = when (path.substringAfterLast('.').lowercase()) {
            "jpg", "jpeg" -> "image/jpeg"
            else -> "image/" + path.substringAfterLast('.').lowercase()
        }
        SessionImageDto(id = "linked:$path", legacyPath = path, name = path.substringAfterLast('/'), caption = match.groupValues[1], mime = mime)
    }.distinctBy { it.legacyPath }.take(16).toList()
}
