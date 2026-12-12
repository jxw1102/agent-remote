package com.bb10d.remote.ui.theme

import androidx.compose.runtime.mutableStateMapOf
import com.bb10d.remote.data.PaletteDto
import com.bb10d.remote.data.StateDto
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.ProvidableCompositionLocal
import androidx.compose.runtime.ReadOnlyComposable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp

/**
 * One binary, two agent identities.
 *
 * The BB10 apps baked the accent in at compile time (brand.hpp); here the
 * accent is data — it follows whichever profile's content is on screen, so a
 * Claude session is warm orange and a Grok session is icon cyan even though
 * they share every screen.
 */
enum class Accent(
    private val builtinTint: Color,
    private val builtinOnTint: Color,
    private val builtinLabel: String,
) {
    Claude(Color(0xFFD97757), Color(0xFF20120C), "Claude"),
    Grok(Color(0xFF00D4FF), Color(0xFF04222A), "Grok"),
    Codex(Color(0xFF484CF4), Color(0xFF15162E), "Codex"),
    DeepSeek(Color(0xFF4D6BFE), Color(0xFF0B1024), "DeepSeek"),
    Cursor(Color(0xFFD946EF), Color(0xFF24082A), "Cursor"),
    Copilot(Color(0xFF8957E5), Color(0xFF160B2A), "Copilot"),
    CodeBuddy(Color(0xFF58C08B), Color(0xFF10281B), "CodeBuddy"),
    Neutral(Color(0xFF9AA4B2), Color(0xFF11151A), "Agent"),
    ;

    // The daemon's value when it has sent one; the built-in otherwise.
    val tint: Color get() = DaemonVocabulary.colour(this, "accent") ?: builtinTint
    val onTint: Color get() = DaemonVocabulary.colour(this, "surface") ?: builtinOnTint
    val label: String get() = DaemonVocabulary.label(this) ?: builtinLabel

    companion object {
        fun forProvider(provider: String?): Accent = when (provider?.lowercase()) {
            "claude" -> Claude
            "grok" -> Grok
            "codex" -> Codex
            "deepseek", "dsh" -> DeepSeek
            "cursor", "cursor-agent" -> Cursor
            "copilot", "github-copilot" -> Copilot
            "codebuddy", "cbc", "codebuddy-code" -> CodeBuddy
            else -> Neutral
        }
    }
}

/**
 * Colours and words the daemon owns: harness palettes (/api/ping) and focus
 * state labels (/api/focus). Web, BlackBerry and the pager already read
 * them; this app hard-coded its own copies, and they had drifted (the Claude
 * heading colour, the Grok light-theme heading). Backed by snapshot state,
 * so a screen repaints when a ping brings a different value.
 */
object DaemonVocabulary {
    private val palettes = mutableStateMapOf<Accent, PaletteDto>()
    private val providerPalettes = mutableStateMapOf<String, PaletteDto>()
    private val focusLabels = mutableStateMapOf<String, String>()
    private val states = mutableStateMapOf<String, StateDto>()

    fun usePalettes(byProvider: Map<String, PaletteDto>) {
        byProvider.forEach { (provider, palette) ->
            providerPalettes[provider] = palette
            val accent = Accent.forProvider(provider)
            if (accent == Accent.Neutral || palette.accent.isBlank()) return@forEach
            if (palettes[accent] != palette) palettes[accent] = palette
        }
    }

    fun providerLabel(provider: String?): String =
        providerPalettes[provider]?.label?.takeIf { it.isNotBlank() }
            ?: provider?.takeIf { Accent.forProvider(it) == Accent.Neutral && it.isNotBlank() }
            ?: Accent.forProvider(provider).label

    fun providerTint(provider: String?): Color =
        providerPalettes[provider]?.accent?.let { parseHex(it) }
            ?: Accent.forProvider(provider).tint

    fun useFocusLabels(labels: Map<String, String>) {
        labels.forEach { (state, label) ->
            if (label.isNotBlank() && focusLabels[state] != label) focusLabels[state] = label
        }
    }

    /** null when the daemon has not said, or said something unparseable. */
    fun colour(accent: Accent, role: String): Color? {
        val p = palettes[accent] ?: return null
        return parseHex(
            when (role) {
                "accent" -> p.accent
                "surface" -> p.surface
                "heading" -> p.heading
                "inline" -> p.inline
                "heading_light" -> p.headingLight
                "inline_light" -> p.inlineLight
                else -> ""
            },
        )
    }

    fun label(accent: Accent): String? = palettes[accent]?.label?.takeIf { it.isNotBlank() }

    fun useStates(list: List<StateDto>) {
        list.forEach { state ->
            if (state.id.isNotBlank() && states[state.id] != state) states[state.id] = state
        }
    }

    /** The daemon's word for a state: /api/ping first, then /api/focus. */
    fun focusLabel(state: String): String? =
        states[state]?.label?.takeIf { it.isNotBlank() } ?: focusLabels[state]

    /** The daemon's colour for a state on this kind of surface, if it has one. */
    fun stateColour(state: String, dark: Boolean): Color? {
        val s = states[state] ?: return null
        return parseHex(if (dark) s.color else s.colorLight)
    }

    /** "#rrggbb" -> opaque colour. */
    fun parseHex(hex: String): Color? {
        val digits = hex.trim().removePrefix("#")
        if (digits.length != 6) return null
        val rgb = digits.toLongOrNull(16) ?: return null
        return Color(0xFF000000 or rgb)
    }
}

/** Extra roles Material3's scheme has no slot for. */
data class RemotePalette(
    val accent: Color,
    val onAccent: Color,
    val userWell: Color,
    val liveWell: Color,
    val codeBg: Color,
    val codeBorder: Color,
    val inlineCode: Color,
    val heading: Color,
    val thought: Color,
    val toolTint: Color,
    val danger: Color,
    val ok: Color,
    val warn: Color,
    val hairline: Color,
    val dim: Color,
)

val LocalPalette: ProvidableCompositionLocal<RemotePalette> = staticCompositionLocalOf {
    darkPalette(Accent.Neutral)
}

private fun darkPalette(accent: Accent) = RemotePalette(
    accent = accent.tint,
    onAccent = accent.onTint,
    userWell = Color(0xFF1B1D22),
    liveWell = Color(0xFF14161A),
    codeBg = Color(0xFF101216),
    codeBorder = Color(0xFF23262D),
    inlineCode = DaemonVocabulary.colour(accent, "inline") ?: when (accent) {
        Accent.Claude -> Color(0xFFE0A183)
        Accent.Codex -> Color(0xFFA9ABFA)
        Accent.DeepSeek -> Color(0xFF93A8FF)
        Accent.Cursor -> Color(0xFFF0ABFC)
        Accent.Copilot -> Color(0xFFD2A8FF)
        Accent.CodeBuddy -> Color(0xFFA8E3C8)
        else -> Color(0xFF67E8F9)
    },
    heading = DaemonVocabulary.colour(accent, "heading") ?: when (accent) {
        Accent.Claude -> Color(0xFFE9A47F)
        Accent.Codex -> Color(0xFF7B7EF7)
        Accent.DeepSeek -> Color(0xFF7B93FF)
        Accent.Cursor -> Color(0xFFE879F9)
        Accent.Copilot -> Color(0xFFB392F0)
        Accent.CodeBuddy -> Color(0xFF7FD4A8)
        else -> Color(0xFFB9A2F0)
    },
    thought = Color(0xFF8B93A3),
    toolTint = Color(0xFF7DD3A8),
    danger = Color(0xFFE5706B),
    ok = Color(0xFF5FC98B),
    warn = Color(0xFFE0B454),
    hairline = Color(0xFF23262D),
    dim = Color(0xFF7A8394),
)

private fun lightPalette(accent: Accent) = RemotePalette(
    accent = accent.tint,
    onAccent = accent.onTint,
    userWell = Color(0xFFEDEFF3),
    liveWell = Color(0xFFF4F6F9),
    codeBg = Color(0xFFF3F4F7),
    codeBorder = Color(0xFFDDE1E8),
    inlineCode = DaemonVocabulary.colour(accent, "inline_light") ?: when (accent) {
        Accent.Claude -> Color(0xFFA9532F)
        Accent.Codex -> Color(0xFF3B3FC4)
        Accent.Cursor -> Color(0xFFA21CAF)
        Accent.Copilot -> Color(0xFF6E40C9)
        Accent.CodeBuddy -> Color(0xFF268253)
        else -> Color(0xFF0B7C93)
    },
    heading = DaemonVocabulary.colour(accent, "heading_light") ?: when (accent) {
        Accent.Claude -> Color(0xFFA9532F)
        Accent.Codex -> Color(0xFF3B3FC4)
        Accent.Cursor -> Color(0xFFA21CAF)
        Accent.Copilot -> Color(0xFF6E40C9)
        Accent.CodeBuddy -> Color(0xFF268253)
        else -> Color(0xFF5B3FA8)
    },
    thought = Color(0xFF5C6472),
    toolTint = Color(0xFF1F7A50),
    danger = Color(0xFFB3261E),
    ok = Color(0xFF1F7A50),
    warn = Color(0xFF8A6100),
    hairline = Color(0xFFDDE1E8),
    dim = Color(0xFF5C6472),
)

private fun schemeFor(accent: Accent, dark: Boolean) = if (dark) {
    darkColorScheme(
        primary = accent.tint,
        onPrimary = accent.onTint,
        primaryContainer = accent.tint.copy(alpha = 0.20f),
        onPrimaryContainer = accent.tint,
        secondary = accent.tint.copy(alpha = 0.85f),
        background = Color(0xFF0B0B0D),
        onBackground = Color(0xFFE6E8EC),
        surface = Color(0xFF101114),
        onSurface = Color(0xFFE6E8EC),
        surfaceVariant = Color(0xFF191B20),
        onSurfaceVariant = Color(0xFFB6BDC9),
        surfaceContainer = Color(0xFF15171B),
        surfaceContainerHigh = Color(0xFF1B1D22),
        surfaceContainerHighest = Color(0xFF212429),
        outline = Color(0xFF3A3E46),
        outlineVariant = Color(0xFF23262D),
        error = Color(0xFFE5706B),
    )
} else {
    lightColorScheme(
        primary = accent.tint,
        onPrimary = Color.White,
        primaryContainer = accent.tint.copy(alpha = 0.16f),
        onPrimaryContainer = accent.onTint,
        secondary = accent.tint,
        background = Color(0xFFFAFAFC),
        onBackground = Color(0xFF15171B),
        surface = Color.White,
        onSurface = Color(0xFF15171B),
        surfaceVariant = Color(0xFFEDEFF3),
        onSurfaceVariant = Color(0xFF454B56),
        surfaceContainer = Color(0xFFF2F4F7),
        surfaceContainerHigh = Color(0xFFEDEFF3),
        surfaceContainerHighest = Color(0xFFE6E9EE),
        outline = Color(0xFFB9BFC9),
        outlineVariant = Color(0xFFDDE1E8),
        error = Color(0xFFB3261E),
    )
}

private val AppTypography = Typography().let { base ->
    base.copy(
        headlineSmall = base.headlineSmall.copy(fontWeight = FontWeight.SemiBold),
        titleMedium = base.titleMedium.copy(fontWeight = FontWeight.SemiBold),
        bodyMedium = base.bodyMedium.copy(lineHeight = 21.sp),
        labelSmall = base.labelSmall.copy(letterSpacing = 0.4.sp),
    )
}

/** Monospace style used by code blocks and the tool ticker. */
val MonoStyle = TextStyle(
    fontFamily = FontFamily.Monospace,
    fontSize = 12.5.sp,
    lineHeight = 18.sp,
)

@Composable
fun AgentRemoteTheme(
    accent: Accent = Accent.Neutral,
    dark: Boolean = isSystemInDarkTheme(),
    content: @Composable () -> Unit,
) {
    val palette = if (dark) darkPalette(accent) else lightPalette(accent)
    CompositionLocalProvider(LocalPalette provides palette) {
        MaterialTheme(
            colorScheme = schemeFor(accent, dark),
            typography = AppTypography,
            content = content,
        )
    }
}

val palette: RemotePalette
    @Composable @ReadOnlyComposable get() = LocalPalette.current
