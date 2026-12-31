package com.agentsanywhere.app.nativeui

import android.app.Application
import android.content.Context
import android.content.ContextWrapper
import androidx.compose.runtime.*
import androidx.compose.ui.platform.LocalContext
import com.agentsanywhere.app.api.ApiClient
import com.agentsanywhere.app.api.AuthResponse
import com.agentsanywhere.app.feature.auth.AuthSessionStore
import com.agentsanywhere.app.feature.update.AppUpdateViewModel

/** Native settings UI with an isolated demo identity. Never read or change a signed-in account. */
@Composable internal fun OfflineSettings(mode:String,setMode:(String)->Unit) {
    val ctx=LocalContext.current
    val api=remember(ctx) {
        val offline=object:ContextWrapper(ctx) {
            override fun getApplicationContext():Context=this
            override fun getSharedPreferences(name:String,mode:Int)=
                baseContext.getSharedPreferences("offline_demo_"+name,mode)
        }
        val store=AuthSessionStore(offline)
        store.saveAuthSession("https://offline.invalid",AuthResponse("demo","admin","","",""))
        NativeApi(ApiClient(),store)
    }
    val updates=remember(ctx){AppUpdateViewModel(ctx.applicationContext as Application)}
    Settings(api,mode,setMode,updates){}
}
