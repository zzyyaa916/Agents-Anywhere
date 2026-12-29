package com.agentsanywhere.app

import android.Manifest
import android.annotation.SuppressLint
import android.content.Intent
import android.net.Uri
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import android.webkit.*
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.viewinterop.AndroidView
import com.agentsanywhere.app.feature.update.AppUpdateViewModel
import com.agentsanywhere.app.ui.screens.update.AppUpdatePromptDialog
import java.io.File

// Bundled UI and remote API share one origin. Native account storage stays separate.
internal fun isWorkspaceOrigin(url: Uri): Boolean =
    url.scheme == "https" && url.encodedAuthority == Uri.parse(BuildConfig.OFFICIAL_SERVER_URL).encodedAuthority

@SuppressLint("SetJavaScriptEnabled")
@Composable
internal fun WebWorkspace(
    updates: AppUpdateViewModel,
    install: (File) -> Unit,
    openLocal: () -> Unit,
) {
    val context = LocalContext.current
    var menu by remember { mutableStateOf(false) }
    var failed by remember { mutableStateOf(false) }
    var loading by remember { mutableStateOf(true) }
    var browser by remember { mutableStateOf<WebView?>(null) }
    var chooser by remember { mutableStateOf<ValueCallback<Array<Uri>>?>(null) }
    var permission by remember { mutableStateOf<PermissionRequest?>(null) }
    val scope = rememberCoroutineScope()
    val document = remember { mutableStateOf<WorkspaceDocument?>(null) }
    val save = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("*/*")) {
        document.value?.selected(it)
    }
    val writer = remember { WorkspaceDocument(context.contentResolver, scope) { save.launch(it) } }
    SideEffect { document.value = writer }
    val single = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        chooser?.onReceiveValue(uri?.takeIf { it.scheme == "content" }?.let { arrayOf(it) })
        chooser = null
    }
    val files = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { uris ->
        chooser?.onReceiveValue(uris.filter { it.scheme == "content" }.toTypedArray().takeIf { it.isNotEmpty() })
        chooser = null
    }
    val camera = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        permission?.let {
            if (granted && isWorkspaceOrigin(it.origin)) it.grant(arrayOf(PermissionRequest.RESOURCE_VIDEO_CAPTURE))
            else it.deny()
        }
        permission = null
    }
    fun external(uri: Uri) {
        if (uri.scheme == "https" || uri.scheme == "http") {
            runCatching { context.startActivity(Intent(Intent.ACTION_VIEW, uri).addCategory(Intent.CATEGORY_BROWSABLE)) }
        }
    }
    val state = updates.state
    LaunchedEffect(updates) { updates.useWebWorkspace() }
    LaunchedEffect(state.installFile) { state.installFile?.let(install) }
    BackHandler {
        val view = browser
        if (view == null || failed) menu = true
        else view.evaluateJavascript("window.aaBack?.() === true") { handled ->
            if (handled != "true") {
                if (view.canGoBack()) view.goBack() else menu = true
            }
        }
    }
    DisposableEffect(Unit) {
        onDispose {
            chooser?.onReceiveValue(null)
            permission?.deny()
            writer.reset()
            browser?.destroy()
        }
    }
    // Use the actual usable window in both orientations, including side cutouts and IME.
    Box(Modifier.fillMaxSize().safeDrawingPadding()) {
        AndroidView(
            modifier = Modifier.fillMaxSize(),
            factory = { ctx ->
                WebView(ctx).apply {
                    browser = this
                    settings.apply {
                        javaScriptEnabled = true
                        domStorageEnabled = true
                        allowFileAccess = false
                        allowContentAccess = false
                        mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
                        useWideViewPort = true
                        loadWithOverviewMode = false
                        setSupportZoom(true)
                        builtInZoomControls = true
                        displayZoomControls = false
                    }
                    if (WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)) {
                        WebViewCompat.addWebMessageListener(
                            this, "aaClientMenu", setOf(BuildConfig.OFFICIAL_SERVER_URL)
                        ) { _, message, origin, mainFrame, _ ->
                            if (mainFrame && isWorkspaceOrigin(origin) &&
                                message.type == androidx.webkit.WebMessageCompat.TYPE_STRING && message.data == "menu") {
                                menu = true
                            }
                        }
                        WebViewCompat.addWebMessageListener(
                            this, "aaDocument", setOf(BuildConfig.OFFICIAL_SERVER_URL)
                        ) { _, message, origin, mainFrame, reply ->
                            if (mainFrame && isWorkspaceOrigin(origin) &&
                                message.type == androidx.webkit.WebMessageCompat.TYPE_STRING) {
                                message.data?.let { writer.receive(reply, it) }
                            }
                        }
                    }
                    webViewClient = object : WebViewClient() {
                        override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse? =
                            ctx.assets.workspaceResponse(request.url, request.method)

                        override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                            if (!request.isForMainFrame || isWorkspaceOrigin(request.url)) return false
                            if (request.hasGesture()) external(request.url)
                            return true
                        }
                        override fun onPageStarted(view: WebView, url: String, icon: android.graphics.Bitmap?) {
                            writer.reset()
                            loading = true
                            failed = false
                        }
                        override fun onPageFinished(view: WebView, url: String) { loading = false }
                        override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
                            if (request.isForMainFrame) { failed = true; loading = false }
                        }
                        override fun onReceivedHttpError(view: WebView, request: WebResourceRequest, errorResponse: WebResourceResponse) {
                            if (request.isForMainFrame) { failed = true; loading = false }
                        }
                    }
                    webChromeClient = object : WebChromeClient() {
                        override fun onShowFileChooser(view: WebView, callback: ValueCallback<Array<Uri>>, params: FileChooserParams): Boolean {
                            if (!isWorkspaceOrigin(Uri.parse(view.url.orEmpty())) || chooser != null) return false
                            chooser = callback
                            val types = params.acceptTypes.filter { it.contains('/') }.ifEmpty { listOf("*/*") }
                            runCatching {
                                if (params.mode == FileChooserParams.MODE_OPEN_MULTIPLE) files.launch(types.toTypedArray())
                                else single.launch(types.toTypedArray())
                            }.onFailure {
                                chooser = null
                                callback.onReceiveValue(null)
                            }
                            return true
                        }
                        override fun onPermissionRequest(request: PermissionRequest) {
                            if (!isWorkspaceOrigin(request.origin) || permission != null ||
                                PermissionRequest.RESOURCE_VIDEO_CAPTURE !in request.resources) {
                                request.deny()
                                return
                            }
                            permission = request
                            camera.launch(Manifest.permission.CAMERA)
                        }
                        override fun onPermissionRequestCanceled(request: PermissionRequest) {
                            if (permission == request) permission = null
                        }
                    }
                    setDownloadListener { url, _, _, _, _ -> external(Uri.parse(url)) }
                    loadUrl(BuildConfig.OFFICIAL_SERVER_URL)
                }
            },
        )
        if (loading) LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
        if (failed) Surface(Modifier.fillMaxSize()) {
            Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.Center) {
                Text("无法连接工作台")
                Button(onClick = { browser?.loadUrl(BuildConfig.OFFICIAL_SERVER_URL) }) { Text("重试") }
                TextButton(onClick = { menu = true }) { Text("客户端选项") }
            }
        }
    }
    if (menu && !state.promptVisible) {
        AlertDialog(
            onDismissRequest = { menu = false },
            title = { Text("Agents Anywhere Fork " + BuildConfig.VERSION_NAME) },
            text = {
                Column(Modifier.verticalScroll(rememberScrollState())) {
                    TextButton(onClick = { updates.showUpdatePrompt() }, enabled = !state.checking) {
                        Text(when {
                            state.checking -> "正在检查更新…"
                            state.checkFailed -> "检查失败，点此重试"
                            state.checked && state.release == null -> "已是最新版 · 重新检查"
                            else -> "检查更新"
                        })
                    }
                    TextButton(onClick = { menu = false; browser?.reload() }) { Text("重新载入工作台") }
                    TextButton(onClick = openLocal) { Text("旧版工具与自定义服务器") }
                }
            },
            confirmButton = { TextButton(onClick = { menu = false }) { Text("继续使用") } },
        )
    }
    AppUpdatePromptDialog(state, updates::downloadUpdate, updates::ignoreVersion)
}
