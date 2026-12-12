package com.bb10d.remote.net

import com.bb10d.remote.data.AttachmentDto
import com.bb10d.remote.data.FocusActionDto
import com.bb10d.remote.data.GoalWatchReplyDto
import com.bb10d.remote.data.GoalsDto
import com.bb10d.remote.data.ChangesDto
import com.bb10d.remote.data.FocusDto
import com.bb10d.remote.data.DropListDto
import com.bb10d.remote.data.ErrorDto
import com.bb10d.remote.data.JobSnapshotDto
import com.bb10d.remote.data.JobStartedDto
import com.bb10d.remote.data.Json
import com.bb10d.remote.data.MessagesDto
import com.bb10d.remote.data.PingDto
import com.bb10d.remote.data.ProjectsDto
import com.bb10d.remote.data.SearchDto
import com.bb10d.remote.data.StepTextDto
import com.bb10d.remote.data.SessionDto
import com.bb10d.remote.data.SessionOptionsDto
import com.bb10d.remote.data.SessionsDto
import com.bb10d.remote.data.ShareDto
import com.bb10d.remote.data.ShellResultDto
import com.bb10d.remote.data.TitleDto
import com.bb10d.remote.data.TuiFrameDto
import com.bb10d.remote.data.UsageDto
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import kotlinx.serialization.KSerializer
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import okhttp3.Headers
import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import java.io.IOException
import java.io.OutputStream
import java.net.SocketTimeoutException
import java.net.URLDecoder
import java.util.concurrent.TimeUnit

/** A failed call, already turned into something worth showing a user. */
class DaemonException(
    val status: Int,
    override val message: String,
    val transport: Boolean = false,
) : Exception(message) {
    /** Wrong/absent token — the UI offers "check the profile" instead of retry. */
    val unauthorized: Boolean get() = status == 401
    val notFound: Boolean get() = status == 404
    /** Daemon refused because the job moved on (queue closed, TUI gone). */
    val conflict: Boolean get() = status == 409
}

/** One finished drop download: the name the daemon served it as, and its size. */
class DropSaved(val name: String, val bytes: Long)

/** Body of GET /api/sessions/<id>/file. */
class LinkedFile(val contentType: String, val bytes: ByteArray)

/**
 * HTTP access to one agentremoted host.
 *
 * Timeouts are per call kind, because the daemon's own costs differ by two
 * orders of magnitude: a ping is instant, but grok's /api/usage resumes a tmux
 * TUI and reads its `/usage` output, and a cold transcript can be megabytes.
 * One global timeout would either abort usage or hang the UI on a dead host.
 */
class DaemonClient(
    baseUrl: String,
    private val token: String,
    private val http: OkHttpClient = shared,
) {
    private val root: HttpUrl? = normalize(baseUrl)

    companion object {
        val shared: OkHttpClient = OkHttpClient.Builder()
            .connectTimeout(8, TimeUnit.SECONDS)
            .readTimeout(30, TimeUnit.SECONDS)
            .writeTimeout(30, TimeUnit.SECONDS)
            .callTimeout(0, TimeUnit.MILLISECONDS)
            .retryOnConnectionFailure(true)
            .build()

        private val JSON_MEDIA = "application/json; charset=utf-8".toMediaType()
        private val OCTET_MEDIA = "application/octet-stream".toMediaType()

        /** Multi-MB uploads over cellular / CF need a long *write* budget. */
        private const val UPLOAD_TIMEOUT_SEC = 180
        /** Stay under Cloudflare's ~100s HTTP timeout on a slow link. */
        private const val UPLOAD_CHUNK_BYTES = 512 * 1024

        /**
         * Recover the filename the daemon served in X-Drop-Name.
         *
         * HTTP/1 headers are latin-1, so a CJK name is percent-encoded UTF-8.
         * ASCII names (including spaces) are sent as-is. URLDecoder treats
         * '+' as space and throws on a stray '%', so those stay literal.
         */
        fun decodeDropName(header: String?, fallback: String): String {
            val raw = header?.trim().orEmpty()
            if (raw.isEmpty()) return fallback
            if ('%' !in raw) return raw
            return try {
                URLDecoder.decode(raw.replace("+", "%2B"), "UTF-8")
                    .ifBlank { fallback }
            } catch (_: IllegalArgumentException) {
                raw
            }
        }

        /**
         * Accept what a person types: "10.0.0.5", "10.0.0.5:8473",
         * "http://host:2095/", "https://nerd.example.com".
         */
        fun normalize(raw: String): HttpUrl? {
            val trimmed = raw.trim().trimEnd('/')
            if (trimmed.isEmpty()) return null
            val withScheme =
                if (trimmed.startsWith("http://") || trimmed.startsWith("https://")) trimmed
                else "http://$trimmed"
            return withScheme.toHttpUrlOrNull()
        }

        /** Default port hint shown in the profile editor. */
        const val DEFAULT_PORT = 8473
    }

    private fun url(path: String, query: Map<String, String> = emptyMap()): HttpUrl {
        val base = root ?: throw DaemonException(0, "This profile has no server address")
        val builder = base.newBuilder()
        path.trim('/').split('/').filter { it.isNotEmpty() }.forEach {
            builder.addPathSegment(it)
        }
        query.forEach { (k, v) -> if (v.isNotEmpty()) builder.addQueryParameter(k, v) }
        return builder.build()
    }

    private fun request(url: HttpUrl): Request.Builder =
        Request.Builder().url(url).header("X-Auth-Token", token)
            .header("Accept", "application/json")

    /**
     * Per-call timeouts. Upload paths must raise **write** as well as read —
     * the shared client defaults to 30s write, which aborts multi-MB posts on
     * cellular and surfaces as daemon "empty upload" / "truncated".
     */
    private fun clientFor(
        readTimeoutSeconds: Int = 0,
        writeTimeoutSeconds: Int = -1,
    ): OkHttpClient {
        val writeSec = when {
            writeTimeoutSeconds >= 0 -> writeTimeoutSeconds
            readTimeoutSeconds > 0 -> readTimeoutSeconds
            else -> -1
        }
        if (readTimeoutSeconds <= 0 && writeSec < 0) return http
        val b = http.newBuilder()
        if (readTimeoutSeconds > 0) {
            b.readTimeout(readTimeoutSeconds.toLong(), TimeUnit.SECONDS)
        }
        if (writeSec > 0) {
            b.writeTimeout(writeSec.toLong(), TimeUnit.SECONDS)
        }
        return b.build()
    }

    private suspend fun <T> call(
        req: Request,
        serializer: KSerializer<T>,
        timeoutSeconds: Int = 0,
    ): T = withContext(Dispatchers.IO) {
        val body = raw(req, timeoutSeconds)
        val text = body.decodeToString()
        try {
            Json.decodeFromString(serializer, text)
        } catch (e: DaemonException) {
            throw e
        } catch (e: Exception) {
            throw DaemonException(0, unreadMessage(text))
        }
    }

    private suspend fun raw(
        req: Request,
        timeoutSeconds: Int = 0,
        writeTimeoutSeconds: Int = -1,
    ): ByteArray = rawResponse(req, timeoutSeconds, writeTimeoutSeconds).second

    private suspend fun rawResponse(
        req: Request,
        timeoutSeconds: Int = 0,
        writeTimeoutSeconds: Int = -1,
    ): Pair<Headers, ByteArray> =
        withContext(Dispatchers.IO) {
            val response: Response = try {
                clientFor(timeoutSeconds, writeTimeoutSeconds).newCall(req).execute()
            } catch (e: SocketTimeoutException) {
                throw DaemonException(
                    0,
                    "Upload timed out — try again on a stronger network, or a smaller file",
                    transport = true,
                )
            } catch (e: IOException) {
                throw DaemonException(
                    0,
                    e.message?.takeIf { it.isNotBlank() } ?: "Could not reach the daemon",
                    transport = true,
                )
            }
            response.use {
                val bytes = it.body?.bytes() ?: ByteArray(0)
                // 2xx includes 202 Accepted (job started) from agentremoted.
                if (it.code !in 200..299) {
                    throw DaemonException(it.code, errorText(it.code, bytes))
                }
                it.headers to bytes
            }
        }

    private fun errorText(code: Int, body: ByteArray): String {
        val text = body.decodeToString()
        val parsed = runCatching {
            Json.decodeFromString(ErrorDto.serializer(), text).error
        }.getOrNull()
        if (!parsed.isNullOrBlank()) return parsed
        // Multi root often returns plain {"error":"…"}; also surface a snippet
        // so misrouted HTML/proxy pages are diagnosable.
        val snip = text.trim().replace(Regex("\\s+"), " ").take(160)
        return when {
            snip.isNotEmpty() && !snip.startsWith("{") ->
                "Daemon returned HTTP $code: $snip"
            code == 401 -> "Token rejected by the daemon"
            code == 404 -> "Not found on the daemon"
            else -> "Daemon returned HTTP $code"
        }
    }

    private fun unreadMessage(text: String): String {
        val snip = text.trim().replace(Regex("\\s+"), " ").take(160)
        return if (snip.isEmpty()) {
            "The daemon sent an empty reply"
        } else {
            "The daemon sent something this app cannot read: $snip"
        }
    }

    /**
     * POST /api/sessions/new and /continue return `{"job_id":"…"}` (HTTP 202).
     * Parse the id without depending only on the generated serializer, so a
     * R8/minifier quirk or an extra field cannot blank the start flow.
     */
    private fun parseJobId(body: ByteArray): String {
        val text = body.decodeToString()
        val obj = runCatching {
            Json.parseToJsonElement(text) as? JsonObject
        }.getOrNull()
        if (obj != null) {
            val id = primitiveString(obj["job_id"])
                ?: primitiveString(obj["jobId"])
            if (!id.isNullOrBlank()) return id
            val err = primitiveString(obj["error"])
            if (!err.isNullOrBlank()) throw DaemonException(0, err)
        }
        // Last resort: typed DTO (same payload shape as older clients).
        val typed = runCatching {
            Json.decodeFromString(JobStartedDto.serializer(), text).jobId
        }.getOrNull()
        if (!typed.isNullOrBlank()) return typed
        throw DaemonException(0, unreadMessage(text))
    }

    private fun primitiveString(el: kotlinx.serialization.json.JsonElement?): String? =
        (el as? JsonPrimitive)?.content?.takeIf { it.isNotBlank() }

    private fun jsonBody(build: JsonObject): RequestBody =
        Json.encodeToString(JsonObject.serializer(), build).toRequestBody(JSON_MEDIA)

    // -- discovery ---------------------------------------------------------

    /** /api/ping is unauthenticated, but the token unlocks models + commands. */
    suspend fun ping(): PingDto =
        call(request(url("api/ping")).get().build(), PingDto.serializer(), timeoutSeconds = 10)

    suspend fun usage(): UsageDto = call(
        request(url("api/usage")).get().build(),
        UsageDto.serializer(),
        // grok has no usage endpoint: it resumes a TUI and scrapes /usage.
        timeoutSeconds = 90,
    )

    suspend fun projects(): ProjectsDto =
        call(request(url("api/projects")).get().build(), ProjectsDto.serializer())

    // -- codex goals -------------------------------------------------------

    /** Every thread the host has a goal for (codex only; empty elsewhere). */
    suspend fun goals(): GoalsDto =
        call(request(url("api/goals")).get().build(), GoalsDto.serializer())

    /** Ask the daemon to keep a goal moving, or to stop. */
    suspend fun setGoalWatch(sessionId: String, on: Boolean): GoalWatchReplyDto = call(
        request(url("api/goals/watch")).post(
            jsonBody(buildJsonObject {
                put("session_id", sessionId)
                put("on", on)
            }),
        ).build(),
        GoalWatchReplyDto.serializer(),
    )

    // -- sessions ----------------------------------------------------------

    suspend fun sessions(projectId: String = "", limit: Int = 40, all: Boolean = false):
        SessionsDto = call(
        request(
            url(
                "api/sessions",
                buildMap {
                    if (projectId.isNotEmpty()) put("project", projectId)
                    put("limit", limit.toString())
                    if (all) put("all", "1")
                },
            ),
        ).get().build(),
        SessionsDto.serializer(),
    )

    suspend fun search(query: String, projectId: String = "", limit: Int = 30, all: Boolean = false):
        SearchDto = call(
        request(
            url(
                "api/sessions/search",
                buildMap {
                    put("q", query)
                    if (projectId.isNotEmpty()) put("project", projectId)
                    put("limit", limit.toString())
                    if (all) put("all", "1")
                },
            ),
        ).get().build(),
        SearchDto.serializer(),
    )

    suspend fun session(id: String): SessionDto =
        call(request(url("api/sessions/$id")).get().build(), SessionDto.serializer())

    // -- focus list --------------------------------------------------------
    //
    // Focus mode asks the daemon for the rows rather than filtering
    // /api/sessions here: a project untouched for weeks falls outside the
    // recency window, and that is exactly the row that must not be lost.

    /** What differs from the last commit in a session's folder (daemon ≥ 2.24). */
    suspend fun changes(sessionId: String, turn: Boolean = false, root: String = ""): ChangesDto {
        val q = buildList {
            if (turn) add("scope=turn")
            // One of the projects the daemon found under the folder (≥ 2.28).
            if (root.isNotEmpty()) add("root=" + java.net.URLEncoder.encode(root, "UTF-8"))
        }
        return call(
            request(url("api/sessions/$sessionId/changes" + if (q.isEmpty()) "" else "?" + q.joinToString("&")))
                .get().build(),
            ChangesDto.serializer(),
        )
    }

    suspend fun focus(): FocusDto =
        call(request(url("api/focus")).get().build(), FocusDto.serializer())

    /** Take a row off Focus (done) or put it back (restore). */
    suspend fun focusDone(sessionId: String, done: Boolean): FocusActionDto = call(
        request(url("api/focus/$sessionId/" + if (done) "done" else "restore"))
            .post(jsonBody(buildJsonObject {})).build(),
        FocusActionDto.serializer(),
    )

    /**
     * Mark a session looked at. Cosmetic only — it dims a finished turn's tag
     * and changes no state.
     */
    suspend fun focusSeen(sessionId: String): FocusActionDto = call(
        request(url("api/focus/$sessionId/seen"))
            .post(jsonBody(buildJsonObject {})).build(),
        FocusActionDto.serializer(),
    )

    /** Rename a session; an empty title drops back to the derived name. */
    suspend fun setTitle(sessionId: String, title: String): TitleDto = call(
        request(url("api/sessions/$sessionId/title")).post(
            jsonBody(buildJsonObject { put("title", title) }),
        ).build(),
        TitleDto.serializer(),
    )

    /**
     * Pin the model (and/or effort) ONE session runs on, daemon >= 2.27.
     *
     * The model belongs to the session, not to this phone: the pin is what
     * every client shows for it and what its next turn uses, whoever sends
     * that turn. An empty string hands the choice back to the harness.
     */
    suspend fun setSessionOptions(
        sessionId: String,
        model: String? = null,
        effort: String? = null,
    ): SessionOptionsDto = call(
        request(url("api/sessions/$sessionId/options")).post(
            jsonBody(
                buildJsonObject {
                    if (model != null) put("model", model)
                    if (effort != null) put("effort", effort)
                },
            ),
        ).build(),
        SessionOptionsDto.serializer(),
    )

    /** Ask the daemon to derive a fresh title from the transcript. */
    suspend fun regenerateTitle(sessionId: String): TitleDto = call(
        request(url("api/sessions/$sessionId/title/regenerate"))
            .post(jsonBody(buildJsonObject {})).build(),
        TitleDto.serializer(),
        timeoutSeconds = 60,
    )

    /** Mint a 7-day read-only share URL hosted by this daemon. */
    suspend fun shareSession(sessionId: String): ShareDto = call(
        request(url("api/sessions/$sessionId/share"))
            .post(jsonBody(buildJsonObject {})).build(),
        ShareDto.serializer(),
    )

    /** offset < 0 asks for the tail, which is what a phone wants first. */
    suspend fun messages(id: String, offset: Int, limit: Int, steps: Boolean = false): MessagesDto = call(
        request(
            url(
                "api/sessions/$id/messages",
                buildMap {
                    if (offset >= 0) put("offset", offset.toString())
                    put("limit", limit.toString())
                    // Process view: attach tool_use/tool_result/thinking steps
                    // to each message. Off = byte-identical to the old reply.
                    if (steps) put("detail", "steps")
                },
            ),
        ).get().build(),
        MessagesDto.serializer(),
        timeoutSeconds = 60,
    )

    /**
     * A host file the session's agent linked (agentremoted ≥ 2.20). The
     * daemon serves it only when the transcript links it and it sits inside
     * the session's working folder; anything else is 404.
     */
    suspend fun sessionImages(sessionId: String): com.bb10d.remote.data.SessionImagesDto = call(
        request(url("api/sessions/$sessionId/images")).get().build(),
        com.bb10d.remote.data.SessionImagesDto.serializer(), timeoutSeconds = 60,
    )

    suspend fun sessionImage(sessionId: String, imageId: String): ByteArray = rawResponse(
        request(url("api/sessions/$sessionId/images/$imageId")).get().build(),
        timeoutSeconds = 60,
    ).second

    suspend fun linkedFile(sessionId: String, path: String): LinkedFile {
        val (headers, bytes) = rawResponse(
            request(url("api/sessions/$sessionId/file", mapOf("path" to path)))
                .header("Accept", "*/*").get().build(),
            timeoutSeconds = 60,
        )
        return LinkedFile(headers["Content-Type"].orEmpty(), bytes)
    }

    /** Full text behind a truncated process step — fetched only on expand. */
    suspend fun stepText(sessionId: String, ref: String): StepTextDto = call(
        request(url("api/sessions/$sessionId/steps/$ref")).get().build(),
        StepTextDto.serializer(),
        timeoutSeconds = 60,
    )

    // -- turns -------------------------------------------------------------

    suspend fun continueSession(
        sessionId: String,
        prompt: String,
        execMode: String,
        model: String,
        effort: String,
    ): String = parseJobId(
        raw(
            request(url("api/sessions/$sessionId/continue")).post(
                jsonBody(
                    buildJsonObject {
                        put("prompt", prompt)
                        // Interactive | Headless UI → daemon permission_mode.
                        put("permission_mode", com.bb10d.remote.data.ExecMode.wire(execMode))
                        put("model", model)
                        put("effort", effort)
                    },
                ),
            ).build(),
        ),
    )

    suspend fun newSession(
        cwd: String,
        prompt: String,
        execMode: String,
        model: String,
        effort: String,
        /** Multi-harness root requires this so the daemon routes the turn. */
        provider: String = "",
        kind: String = "session",
    ): String = parseJobId(
        raw(
            request(url("api/sessions/new")).post(
                jsonBody(
                    buildJsonObject {
                        put("kind", kind)
                        put("cwd", cwd)
                        put("prompt", prompt)
                        put("permission_mode", com.bb10d.remote.data.ExecMode.wire(execMode))
                        put("model", model)
                        put("effort", effort)
                        if (provider.isNotBlank()) put("provider", provider)
                    },
                ),
            ).build(),
        ),
    )

    suspend fun job(jobId: String, since: Int): JobSnapshotDto = call(
        request(url("api/jobs/$jobId", mapOf("since" to since.toString()))).get().build(),
        JobSnapshotDto.serializer(),
    )

    suspend fun stop(jobId: String) {
        raw(request(url("api/jobs/$jobId/stop")).post(jsonBody(buildJsonObject {})).build())
    }

    /** Interactive turns: type straight into the host TUI, no daemon queue. */
    suspend fun input(jobId: String, prompt: String) {
        raw(
            request(url("api/jobs/$jobId/input"))
                .post(jsonBody(buildJsonObject { put("prompt", prompt) })).build(),
        )
    }

    /**
     * Live TUI pane capture for a session.
     * [ansi] requests coloured SGR (web/Android). Default plain is for BB.
     */
    suspend fun tui(sessionId: String, ansi: Boolean = true): TuiFrameDto = call(
        request(
            url(
                "api/sessions/$sessionId/tui",
                if (ansi) mapOf("ansi" to "1") else emptyMap(),
            ),
        ).get().build(),
        TuiFrameDto.serializer(),
        timeoutSeconds = 15,
    )

    /** Inject keys and/or literal text into the session's Live TUI. */
    suspend fun tuiKeys(sessionId: String, keys: List<String> = emptyList(), text: String = "") {
        raw(
            request(url("api/sessions/$sessionId/tui/keys")).post(
                jsonBody(
                    buildJsonObject {
                        if (keys.isNotEmpty()) {
                            put(
                                "keys",
                                kotlinx.serialization.json.JsonArray(
                                    keys.map { kotlinx.serialization.json.JsonPrimitive(it) },
                                ),
                            )
                        }
                        if (text.isNotEmpty()) put("text", text)
                    },
                ),
            ).build(),
        )
    }

    suspend fun queue(jobId: String, prompt: String) {
        raw(
            request(url("api/jobs/$jobId/queue"))
                .post(jsonBody(buildJsonObject { put("prompt", prompt) })).build(),
        )
    }

    suspend fun cancelQueued(jobId: String, queueId: String) {
        raw(
            request(url("api/jobs/$jobId/queue/$queueId/cancel"))
                .post(jsonBody(buildJsonObject {})).build(),
        )
    }

    suspend fun answerPermission(jobId: String, requestId: String, allow: Boolean, message: String = "") {
        raw(
            request(url("api/jobs/$jobId/permission")).post(
                jsonBody(
                    buildJsonObject {
                        put("request_id", requestId)
                        put("allow", allow)
                        put("message", message)
                    },
                ),
            ).build(),
        )
    }

    /** answers: one list of chosen labels per question; null cancels the panel. */
    suspend fun answerQuestion(
        jobId: String,
        requestId: String,
        answers: List<List<String>>?,
        notes: List<String> = emptyList(),
    ) {
        val body = buildJsonObject {
            put("request_id", requestId)
            if (answers == null) {
                put("cancel", true)
            } else {
                put(
                    "answers",
                    JsonArray(
                        answers.map { picks -> JsonArray(picks.map { JsonPrimitive(it) }) },
                    ),
                )
                if (notes.isNotEmpty()) {
                    put("notes", JsonArray(notes.map { JsonPrimitive(it) }))
                }
            }
        }
        raw(request(url("api/jobs/$jobId/question")).post(jsonBody(body)).build())
    }

    suspend fun shell(command: String, sessionId: String, cwd: String): ShellResultDto = call(
        request(url("api/shell")).post(
            jsonBody(
                buildJsonObject {
                    put("command", command)
                    if (sessionId.isNotEmpty()) put("session_id", sessionId)
                    if (cwd.isNotEmpty()) put("cwd", cwd)
                },
            ),
        ).build(),
        ShellResultDto.serializer(),
        timeoutSeconds = 40,
    )

    // -- files -------------------------------------------------------------

    /**
     * POST raw bytes to /api/attachments?name=… → host path for the prompt.
     * Parses path defensively (same idea as [parseJobId]) so R8/extra fields
     * cannot leave the composer without an `[attached: …]` marker.
     *
     * Always sets a fixed [Content-Length] body (no chunked encoding) so the
     * daemon never sees "empty upload", and uses a long write timeout for
     * multi-MB photos over cellular. Retries interrupted chunks with backoff, preserving the upload ID.
     */
    suspend fun uploadAttachment(
        name: String,
        bytes: ByteArray,
        chunked: Boolean = false,
        compress: Boolean = false,
        onProgress: (sent: Int, total: Int) -> Unit = { _, _ -> },
    ): AttachmentDto {
        val safe = name.ifBlank { "file" }
        require(bytes.isNotEmpty()) { "empty file" }
        if (chunked && bytes.size > UPLOAD_CHUNK_BYTES) {
            val id = java.util.UUID.randomUUID().toString().replace("-", "")
            val total = (bytes.size + UPLOAD_CHUNK_BYTES - 1) / UPLOAD_CHUNK_BYTES
            // Bounded workers keep slow request round trips from serializing
            // the entire file. The daemon accepts chunks in any order.
            val acknowledged = java.util.concurrent.atomic.AtomicInteger(0)
            val replies = coroutineScope {
                List(minOf(4, total)) { worker ->
                    async {
                        var complete: AttachmentDto? = null
                        var i = worker
                        while (i < total) {
                            val from = i * UPLOAD_CHUNK_BYTES
                            val to = minOf(bytes.size, from + UPLOAD_CHUNK_BYTES)
                            val reply = postAttachmentBytes(
                                safe, bytes.copyOfRange(from, to),
                                mapOf("name" to safe, "upload_id" to id,
                                    "index" to i.toString(), "total" to total.toString()),
                                compress = compress,
                            )
                            onProgress(acknowledged.addAndGet(to - from), bytes.size)
                            if (reply.path.isNotBlank()) complete = reply
                            i += 4
                        }
                        complete
                    }
                }.awaitAll()
            }
            return replies.filterNotNull().firstOrNull()
                ?: throw DaemonException(0, "daemon returned no path")
        }
        val done = postAttachmentBytes(safe, bytes, mapOf("name" to safe), compress)
        onProgress(bytes.size, bytes.size)
        return done
    }

    private suspend fun postAttachmentBytes(
        name: String,
        bytes: ByteArray,
        query: Map<String, String>,
        compress: Boolean = false,
    ): AttachmentDto {
        val zipped = if (compress && bytes.size >= 8192) withContext(Dispatchers.IO) {
            val out = java.io.ByteArrayOutputStream()
            java.util.zip.GZIPOutputStream(out).use { it.write(bytes) }
            out.toByteArray().takeIf { it.size < bytes.size * 0.9 }
        } else null
        val wire = zipped ?: bytes
        val body = object : RequestBody() {
            override fun contentType() = OCTET_MEDIA
            override fun contentLength() = wire.size.toLong()
            override fun writeTo(sink: okio.BufferedSink) {
                sink.write(wire)
            }
        }
        val req = request(url("api/attachments", query))
            .post(body)
            .header("Content-Type", "application/octet-stream")
            .header("Content-Length", wire.size.toString())
            .apply { if (zipped != null) header("Content-Encoding", "gzip") }
            .build()
        var last: Exception? = null
        repeat(4) { attempt ->
            try {
                val raw = raw(
                    req,
                    timeoutSeconds = UPLOAD_TIMEOUT_SEC,
                    writeTimeoutSeconds = UPLOAD_TIMEOUT_SEC,
                )
                return parseAttachment(raw)
            } catch (e: kotlinx.coroutines.CancellationException) {
                throw e
            } catch (e: DaemonException) {
                last = e
                // A fixed-length body interrupted by the tunnel arrives as
                // HTTP 400. Retry the same upload ID/index so stored chunks
                // are preserved and this chunk is safely overwritten.
                val interrupted = e.status == 400 &&
                    (e.message.startsWith("upload truncated (", ignoreCase = true) ||
                        e.message.startsWith("empty upload (", ignoreCase = true))
                val retryable = e.transport || interrupted || e.status == 408 ||
                    e.status == 429 || e.status in 500..599
                if (!retryable || attempt == 3) throw e
            } catch (e: IOException) {
                last = e
                if (attempt == 3) throw e
            }
            delay(500L shl attempt)
        }
        throw last ?: DaemonException(0, "Upload failed", transport = true)
    }

    private fun parseAttachment(body: ByteArray): AttachmentDto {
        val text = body.decodeToString()
        val obj = runCatching {
            Json.parseToJsonElement(text) as? JsonObject
        }.getOrNull()
        if (obj != null) {
            // A chunk the daemon has stored while it waits for the rest:
            // {"ok": true, "complete": false} and deliberately no path yet.
            // Treating that as a failure is why every Android upload over one
            // chunk (512 KB) died right after the first chunk.
            val complete = (obj["complete"] as? JsonPrimitive)?.content?.toBooleanStrictOrNull()
            val okFlag = (obj["ok"] as? JsonPrimitive)?.content?.toBooleanStrictOrNull()
            if (complete == false && okFlag != false) {
                return AttachmentDto(ok = true, path = "", size = 0, complete = false)
            }
            val path = primitiveString(obj["path"]).orEmpty()
            if (path.isNotBlank()) {
                val size = (obj["size"] as? JsonPrimitive)?.content?.toLongOrNull() ?: 0L
                val ok = (obj["ok"] as? JsonPrimitive)?.content?.toBooleanStrictOrNull() ?: true
                return AttachmentDto(ok = ok, path = path, size = size)
            }
            val err = primitiveString(obj["error"])
            if (!err.isNullOrBlank()) throw DaemonException(0, err)
        }
        val typed = runCatching {
            Json.decodeFromString(AttachmentDto.serializer(), text)
        }.getOrNull()
        if (typed != null && typed.path.isNotBlank()) return typed
        throw DaemonException(0, unreadMessage(text))
    }

    suspend fun dropList(): DropListDto =
        call(request(url("api/drop")).get().build(), DropListDto.serializer())

    /**
     * Streams one drop entry into the stream [start] opens, so its size never
     * touches the heap (the whole-body read capped downloads at what fit in
     * RAM, and the daemon used to refuse anything over 64 MB).
     *
     * The daemon names what it actually served in X-Drop-Name — a folder
     * arrives zipped as `<name>.zip` — and [start] gets that name. The read
     * timeout is an IDLE limit (60 s without a byte), not a total one. When
     * the daemon serves the file with Accept-Ranges (2.14.2+), a dropped link
     * resumes with Range + If-Range; if the host's copy changed meanwhile the
     * reply is a whole 200 and [start] is called again to begin from zero.
     */
    suspend fun dropDownload(
        name: String,
        start: (served: String) -> OutputStream,
        onProgress: (received: Long, total: Long) -> Unit = { _, _ -> },
    ): DropSaved = withContext(Dispatchers.IO) {
        val client = clientFor(readTimeoutSeconds = 60)
        var out: OutputStream? = null
        var served = name
        var got = 0L
        var total = 0L
        var etag = ""
        var resumable = false
        var attempt = 0
        try {
            while (true) {
                val builder = request(url("api/drop/$name")).get()
                if (got > 0) {
                    builder.header("Range", "bytes=$got-")
                    if (etag.isNotEmpty()) builder.header("If-Range", etag)
                }
                try {
                    client.newCall(builder.build()).execute().use { resp ->
                        if (resp.code !in 200..299) {
                            val bytes = resp.body?.bytes() ?: ByteArray(0)
                            throw DaemonException(resp.code, errorText(resp.code, bytes))
                        }
                        served = decodeDropName(resp.header("X-Drop-Name"), served)
                        total = resp.header("X-Drop-Size")?.toLongOrNull() ?: total
                        etag = resp.header("ETag") ?: etag
                        resumable = resp.header("Accept-Ranges") == "bytes"
                        var sink = out
                        if (sink == null || resp.code != 206) {
                            runCatching { sink?.close() }
                            sink = start(served)
                            out = sink
                            got = 0
                        }
                        val src = resp.body?.byteStream() ?: throw IOException("empty reply")
                        val buf = ByteArray(64 * 1024)
                        while (true) {
                            val n = src.read(buf)
                            if (n < 0) break
                            sink.write(buf, 0, n)
                            got += n
                            onProgress(got, total)
                        }
                        if (total > 0 && got < total) throw IOException("connection closed early")
                    }
                    out?.close()
                    out = null
                    return@withContext DropSaved(served, got)
                } catch (e: IOException) {
                    // Only a resumable, part-received file is worth another go.
                    if (!(resumable && got > 0) || attempt >= 8) {
                        throw DaemonException(
                            0,
                            if (e is SocketTimeoutException) {
                                "The download stalled (no data for 60 s)"
                            } else {
                                e.message?.takeIf { it.isNotBlank() } ?: "Download failed"
                            },
                            transport = true,
                        )
                    }
                    delay(minOf(15_000L, 1000L shl attempt))
                    attempt++
                }
            }
            @Suppress("UNREACHABLE_CODE")
            error("unreachable")
        } finally {
            runCatching { out?.close() }
        }
    }

    suspend fun dropDelete(name: String) {
        raw(request(url("api/drop/$name/delete")).post(jsonBody(buildJsonObject {})).build())
    }

    /** The URL the SSE status stream lives on, for [StatusStream]. */
    fun statusUrl(): HttpUrl = url("sse/status")

    /** Live TUI frames, pushed when the pane changes (agentremoted ≥ 2.22). */
    fun tuiStreamUrl(sessionId: String, ansi: Boolean = true): HttpUrl = url(
        "sse/sessions/$sessionId/tui",
        if (ansi) mapOf("ansi" to "1") else emptyMap(),
    )

    fun authHeader(): Pair<String, String> = "X-Auth-Token" to token
}
