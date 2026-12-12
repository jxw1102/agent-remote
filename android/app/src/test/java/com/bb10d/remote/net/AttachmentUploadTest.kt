package com.bb10d.remote.net

import kotlinx.coroutines.runBlocking
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.Response
import okhttp3.ResponseBody.Companion.toResponseBody
import okio.Buffer
import org.junit.Assert.*
import org.junit.Test

class AttachmentUploadTest {
    @Test fun threeMegabytesSurviveInterruptedChunk() = runBlocking {
        val original = ByteArray(3 * 1024 * 1024 + 19) { (it * 31).toByte() }
        val parts = sortedMapOf<Int, ByteArray>()
        val ids = mutableSetOf<String>()
        var interrupted = false
        var calls = 0
        val http = OkHttpClient.Builder().addInterceptor { chain ->
            synchronized(parts) {
            val req = chain.request()
            calls++
            assertEquals("/api/attachments", req.url.encodedPath)
            ids.add(req.url.queryParameter("upload_id")!!)
            val index = req.url.queryParameter("index")!!.toInt()
            val total = req.url.queryParameter("total")!!.toInt()
            val buffer = Buffer()
            req.body!!.writeTo(buffer)
            val bytes = buffer.readByteArray()
            assertEquals(bytes.size.toLong(), req.body!!.contentLength())
            assertTrue(bytes.size <= 512 * 1024)
            val fail = index == 2 && !interrupted
            val body = if (fail) {
                interrupted = true
                """{"error":"upload truncated (65536 of 524288 bytes) — network dropped mid-transfer"}"""
            } else {
                parts[index] = bytes
                if (parts.size == total)
                    """{"ok":true,"complete":true,"path":"/uploads/test.bin","size":${original.size}}"""
                else """{"ok":true,"complete":false}"""
            }
            Response.Builder().request(req).protocol(Protocol.HTTP_1_1)
                .code(if (fail) 400 else 200).message("test")
                .body(body.toResponseBody()).build()
            }
        }.build()
        val result = DaemonClient("http://localhost:8473", "test", http)
            .uploadAttachment("test.bin", original, chunked = true)
        assertEquals("/uploads/test.bin", result.path)
        assertEquals(original.size.toLong(), result.size)
        assertEquals(1, ids.size)
        assertEquals(parts.size + 1, calls)
        val assembled = Buffer()
        parts.values.forEach { assembled.write(it) }
        assertArrayEquals(original, assembled.readByteArray())
    }

    @Test fun latencyIsOverlappedWithAtMostFourRequests() = runBlocking {
        val active = java.util.concurrent.atomic.AtomicInteger()
        val peak = java.util.concurrent.atomic.AtomicInteger()
        val received = java.util.concurrent.atomic.AtomicInteger()
        val original = ByteArray(3 * 1024 * 1024)
        val progress = mutableListOf<Int>()
        val http = OkHttpClient.Builder().addInterceptor { chain ->
            val count = active.incrementAndGet()
            peak.updateAndGet { maxOf(it, count) }
            // Deliberately finish chunks out of order.
            val index = chain.request().url.queryParameter("index")!!.toInt()
            Thread.sleep(if (index == 0) 300 else 25)
            val done = received.incrementAndGet() == 6
            active.decrementAndGet()
            Response.Builder().request(chain.request()).protocol(Protocol.HTTP_1_1)
                .code(200).message("test").body((if (done)
                    """{"ok":true,"complete":true,"path":"/uploads/parallel.bin","size":${original.size}}"""
                    else """{"ok":true,"complete":false}""").toResponseBody()).build()
        }.build()
        val result = DaemonClient("http://localhost:8473", "test", http)
            .uploadAttachment("parallel.bin", original, chunked = true) { sent, _ -> progress.add(sent) }
        assertEquals("/uploads/parallel.bin", result.path)
        assertEquals(4, peak.get())
        assertEquals(0, active.get())
        assertEquals(6, received.get())
        assertEquals(original.size, progress.last())
        assertEquals(progress.sorted(), progress)
    }

    @Test fun compressedTransferPreservesOriginalBytes() = runBlocking {
        val original = ByteArray(3 * 1024 * 1024) { (it % 32).toByte() }
        val parts = java.util.concurrent.ConcurrentSkipListMap<Int, ByteArray>()
        val wireBytes = java.util.concurrent.atomic.AtomicInteger()
        val http = OkHttpClient.Builder().addInterceptor { chain ->
            val req = chain.request()
            assertEquals("gzip", req.header("Content-Encoding"))
            val buf = Buffer(); req.body!!.writeTo(buf)
            val wire = buf.readByteArray(); wireBytes.addAndGet(wire.size)
            val decoded = java.util.zip.GZIPInputStream(wire.inputStream()).readBytes()
            val index = req.url.queryParameter("index")!!.toInt()
            val body = synchronized(parts) {
                parts[index] = decoded
                if (parts.size == 6) """{"ok":true,"complete":true,"path":"/uploads/compressed.tar","size":${original.size}}"""
                else """{"ok":true,"complete":false}"""
            }
            Response.Builder().request(req).protocol(Protocol.HTTP_1_1).code(200)
                .message("test").body(body.toResponseBody()).build()
        }.build()
        val result = DaemonClient("http://localhost:8473", "test", http)
            .uploadAttachment("compressed.tar", original, chunked = true, compress = true)
        assertEquals("/uploads/compressed.tar", result.path)
        val assembled = Buffer(); parts.values.forEach { assembled.write(it) }
        assertArrayEquals(original, assembled.readByteArray())
        assertTrue(wireBytes.get() < original.size / 10)
    }

    @Test fun permanentRejectionIsNotRetried() = runBlocking {
        var calls = 0
        val http = OkHttpClient.Builder().addInterceptor { chain ->
            calls++
            Response.Builder().request(chain.request()).protocol(Protocol.HTTP_1_1)
                .code(413).message("too large")
                .body("""{"error":"attachment too large"}""".toResponseBody()).build()
        }.build()
        try {
            DaemonClient("http://localhost:8473", "test", http)
                .uploadAttachment("test.bin", ByteArray(16), chunked = true)
            fail("Expected a size rejection")
        } catch (e: DaemonException) { assertEquals(413, e.status) }
        assertEquals(1, calls)
    }
}
