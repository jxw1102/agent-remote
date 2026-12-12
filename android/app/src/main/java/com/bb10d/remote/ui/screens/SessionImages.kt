package com.bb10d.remote.ui.screens

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import androidx.compose.foundation.Image
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.rememberTransformableState
import androidx.compose.foundation.gestures.transformable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import com.bb10d.remote.data.SessionImageDto
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

private suspend fun decodePreview(bytes: ByteArray): Bitmap? = withContext(Dispatchers.IO) {
    val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
    BitmapFactory.decodeByteArray(bytes, 0, bytes.size, bounds)
    var sample = 1
    while (bounds.outWidth / sample > 1600 || bounds.outHeight / sample > 1600) sample *= 2
    BitmapFactory.decodeByteArray(bytes, 0, bytes.size, BitmapFactory.Options().apply { inSampleSize = sample })
}

@Composable
internal fun SessionImageCard(
    image: SessionImageDto,
    scopeKey: String,
    load: suspend (SessionImageDto) -> ByteArray,
) {
    var bytes by remember(scopeKey, image.id) { mutableStateOf<ByteArray?>(null) }
    var bitmap by remember(scopeKey, image.id) { mutableStateOf<Bitmap?>(null) }
    var error by remember(scopeKey, image.id) { mutableStateOf<String?>(null) }
    var attempt by remember { mutableIntStateOf(0) }
    var viewing by remember { mutableStateOf(false) }
    LaunchedEffect(scopeKey, image.id, attempt) {
        error = null
        try {
            val data = load(image)
            bitmap = decodePreview(data)
            bytes = data
            if (bitmap == null) error = "This image format cannot be displayed."
        } catch (e: kotlinx.coroutines.CancellationException) { throw e }
        catch (e: Exception) { error = e.message ?: "Image unavailable" }
    }
    Card(Modifier.fillMaxWidth().padding(vertical = 6.dp).clickable {
        if (bytes != null) viewing = true else attempt++
    }) {
        Box(Modifier.fillMaxWidth().height(190.dp), contentAlignment = Alignment.Center) {
            val preview = bitmap
            if (preview != null) Image(preview.asImageBitmap(), image.caption.ifBlank { image.name },
                contentScale = ContentScale.Fit, modifier = Modifier.fillMaxSize())
            else if (error != null) Text("$error · tap to retry", Modifier.padding(12.dp))
            else CircularProgressIndicator()
        }
        Text(image.caption.ifBlank { image.name }, Modifier.padding(12.dp), style = MaterialTheme.typography.labelMedium)
    }
    val data = bytes
    if (viewing && data != null) SessionImageViewer(image, bitmap) { viewing = false }
}

@Composable
private fun SessionImageViewer(image: SessionImageDto, bitmap: Bitmap?, onDismiss: () -> Unit) {
    var zoom by remember { mutableFloatStateOf(1f) }
    var pan by remember { mutableStateOf(Offset.Zero) }
    val transform = rememberTransformableState { scale, offset, _ ->
        zoom = (zoom * scale).coerceIn(1f, 8f)
        pan = if (zoom == 1f) Offset.Zero else pan + offset
    }
    Dialog(onDismissRequest = onDismiss, properties = DialogProperties(usePlatformDefaultWidth = false)) {
        Surface(Modifier.fillMaxSize(), color = Color(0xff10141b)) {
            Box(Modifier.fillMaxSize().transformable(transform), contentAlignment = Alignment.Center) {
                if (bitmap != null) Image(bitmap.asImageBitmap(), image.caption.ifBlank { image.name },
                    contentScale = ContentScale.Fit,
                    modifier = Modifier.fillMaxSize().graphicsLayer {
                        scaleX = zoom; scaleY = zoom; translationX = pan.x; translationY = pan.y
                    })
            }
        }
    }
}

@Composable
internal fun SessionImagesDialog(
    scopeKey: String,
    list: suspend () -> List<SessionImageDto>,
    load: suspend (SessionImageDto) -> ByteArray,
    onDismiss: () -> Unit,
) {
    var images by remember(scopeKey) { mutableStateOf<List<SessionImageDto>?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var attempt by remember { mutableIntStateOf(0) }
    LaunchedEffect(scopeKey, attempt) {
        error = null
        try { images = list() }
        catch (e: kotlinx.coroutines.CancellationException) { throw e }
        catch (e: Exception) { error = e.message ?: "Cannot load images" }
    }
    AlertDialog(onDismissRequest = onDismiss, title = { Text("Session images") },
        properties = DialogProperties(usePlatformDefaultWidth = false),
        modifier = Modifier.padding(12.dp),
        text = {
            LazyColumn(Modifier.fillMaxWidth().heightIn(max = 600.dp)) {
                if (error != null) item { Text(error!!) }
                else if (images == null) item { CircularProgressIndicator() }
                else if (images!!.isEmpty()) item { Text("No images yet. Ask the agent to save an image and link it in its reply.") }
                items(images.orEmpty(), key = { it.id }) { image -> SessionImageCard(image, scopeKey, load) }
            }
        },
        confirmButton = { TextButton(onClick = onDismiss) { Text("Close") } },
        dismissButton = { TextButton(onClick = { attempt++ }) { Text("Refresh") } },
    )
}
