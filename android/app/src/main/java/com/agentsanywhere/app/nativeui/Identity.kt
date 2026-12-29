@file:OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class, androidx.compose.material3.ExperimentalMaterial3Api::class)
package com.agentsanywhere.app.nativeui

import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.agentsanywhere.app.R
import com.agentsanywhere.app.api.*
import kotlinx.coroutines.*
import org.json.JSONArray
import org.json.JSONObject

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import android.content.Context
import com.agentsanywhere.app.feature.auth.AuthController
import com.agentsanywhere.app.feature.auth.AuthSessionStore
import com.agentsanywhere.app.BuildConfig
import com.google.mlkit.vision.barcode.BarcodeScanning
import com.google.mlkit.vision.common.InputImage

private fun Context.thumbnail(uri:Uri,max:Int):Bitmap {
    val bounds=BitmapFactory.Options().apply { inJustDecodeBounds=true }
    contentResolver.openInputStream(uri)?.use {BitmapFactory.decodeStream(it,null,bounds)}
    require(bounds.outWidth>0 && bounds.outHeight>0){uiText("请选择有效图片")}
    val options=BitmapFactory.Options()
    while(maxOf(bounds.outWidth,bounds.outHeight)/options.inSampleSize>max)options.inSampleSize*=2
    return requireNotNull(contentResolver.openInputStream(uri)?.use {BitmapFactory.decodeStream(it,null,options)}){uiText("请选择有效图片")}
}
@Composable internal fun Avatar(auth:AuthController,a:Actions,user:J,reload:()->Unit) {
    val ctx=LocalContext.current
    val picker=rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        if(uri!=null)a.run {
            val encoded=withContext(Dispatchers.IO) {
                val bitmap=ctx.thumbnail(uri,512)
                val side=minOf(bitmap.width,bitmap.height)
                val crop=Bitmap.createBitmap(bitmap,(bitmap.width-side)/2,(bitmap.height-side)/2,side,side)
                val stream=java.io.ByteArrayOutputStream()
                Bitmap.createScaledBitmap(crop,192,192,true).compress(Bitmap.CompressFormat.JPEG,85,stream)
                "data:image/jpeg;base64,"+android.util.Base64.encodeToString(stream.toByteArray(),android.util.Base64.NO_WRAP)
            }
            auth.updateAvatar(encoded).getOrThrow();reload()
        }
    }
    val image=user.s("avatar")
    if(image.startsWith("data:image/")) coil3.compose.AsyncImage(image,uiText("头像"),Modifier.size(64.dp).clip(RoundedCornerShape(50)))
    Wrap {
        Act(uiText("修改头像"),enabled=!a.busy){picker.launch("image/*")}
        if(image!="") Act(uiText("移除头像"),enabled=!a.busy){a.run {auth.clearAvatar().getOrThrow();reload()}}
    }
}
@Composable internal fun ScanLogin(store:AuthSessionStore,expected:String,done:()->Unit) {
    val ctx=LocalContext.current
    val scope=rememberCoroutineScope()
    val auth=remember(store){AuthController(AuthApi(),store)}
    var message by remember {mutableStateOf("")}
    var ticket by remember {mutableStateOf("")}
    var waiting by remember {mutableStateOf(false)}
    fun decode(bitmap:Bitmap) {
        val scanner=BarcodeScanning.getClient()
        scanner.process(InputImage.fromBitmap(bitmap,0)).addOnSuccessListener { codes ->
            val value=codes.firstOrNull()?.rawValue.orEmpty()
            val json=runCatching {J(value)}.getOrNull()
            val target=normalizeServerOrigin(json?.s("serverUrl","webUrl").orEmpty())
            val host=normalizeServerOrigin(expected.ifBlank {BuildConfig.OFFICIAL_SERVER_URL})
            if(host==null || target!=host || json?.s("type")!="agents-anywhere.mobile-login") {
                message=uiText("请使用所选服务器的手机连接二维码")
            } else ticket=value
        }.addOnFailureListener {message=uiText("未识别到二维码")}.addOnCompleteListener {scanner.close()}
    }
    val photo=rememberLauncherForActivityResult(ActivityResultContracts.TakePicturePreview()){ bitmap ->bitmap?.let(::decode)}
    val permission=rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()){ allowed ->
        if(allowed)photo.launch(null) else message=uiText("未授权相机，可从相册选择二维码")
    }
    val album=rememberLauncherForActivityResult(ActivityResultContracts.GetContent()){ uri->
        if(uri!=null)scope.launch {
            try {decode(withContext(Dispatchers.IO){ctx.thumbnail(uri,1800)})}
            catch(e:Exception){message=e.hint()}
        }
    }
    if(waiting) {
        LaunchedEffect(ticket) {
            try {
                val payload=auth.requestMobileLoginFromQr(ticket,android.os.Build.MODEL).getOrThrow()
                repeat(90) {
                    when(auth.mobileLoginStatus(payload).getOrThrow().status) {
                        "approved"->{auth.exchangeMobileLogin(payload).getOrThrow();done();return@LaunchedEffect}
                        "rejected","expired","consumed"->{message=uiText("已拒绝或二维码已失效");waiting=false;return@LaunchedEffect}
                    }
                    delay(2000)
                }
                message=uiText("等待确认超时，请重新扫码")
            } catch(e:Exception){message=e.hint()}
            finally {waiting=false;ticket=""}
        }
        Note(uiText("等待电脑端确认登录"))
        Act(uiText("取消")){waiting=false}
    } else Wrap {
        Act(uiText("扫码登录")){permission.launch(android.Manifest.permission.CAMERA)}
        Act(uiText("从相册选择二维码")){album.launch("image/*")}
    }
    if(message!="")Note(message,red)
    if(ticket!="" && !waiting) AlertDialog(onDismissRequest={ticket=""},title={Heading(uiText("确认登录"))},
        text={Note(expected.ifBlank {BuildConfig.OFFICIAL_SERVER_URL})},confirmButton={Act(uiText("连接"),true){waiting=true}},dismissButton={Act(uiText("取消")){ticket=""}})
}
