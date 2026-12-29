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

import androidx.compose.ui.geometry.*
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics

@Composable internal fun Symbol(id:Int,color:Color=dim,label:String="") {
    Canvas(Modifier.size(19.dp).semantics { if(label!="")contentDescription=label }) {
        val u=size.width/24f
        fun line(x:Int,y:Int,x2:Int,y2:Int) {
            drawLine(color,Offset(x*u,y*u),Offset(x2*u,y2*u),1.8f*u,StrokeCap.Round)
        }
        val outline=Stroke(1.8f*u)
        when(id) {
            0 -> drawPath(Path().apply {
                moveTo(3*u,6*u);quadraticBezierTo(3*u,3*u,6*u,3*u);lineTo(18*u,3*u)
                quadraticBezierTo(21*u,3*u,21*u,6*u);lineTo(21*u,16*u)
                quadraticBezierTo(21*u,19*u,18*u,19*u);lineTo(7*u,19*u);lineTo(3*u,22*u);close()
            },color,style=outline)
            1 -> {
                drawRoundRect(color,Offset(3*u,3*u),Size(18*u,18*u),CornerRadius(2*u),outline)
                line(9,3,9,21);line(15,3,15,21)
            }
            3 -> {
                drawCircle(color,4*u,Offset(9*u,7*u),style=outline)
                drawArc(color,180f,180f,false,Offset(2*u,14*u),Size(14*u,12*u),style=outline)
                drawArc(color,-85f,170f,false,Offset(11*u,3*u),Size(8*u,8*u),style=outline)
                line(18,15,21,18);line(21,18,21,20)
            }
            4 -> {line(4,14,4,21);line(12,3,12,21);line(20,9,20,21)}
            7 -> {line(7,4,17,4);line(9,4,9,10);line(15,4,15,10);line(9,10,5,14);line(15,10,19,14);line(5,14,19,14);line(12,14,12,21)}
            8 -> {drawRoundRect(color,Offset(4*u,7*u),Size(16*u,13*u),CornerRadius(2*u),outline);line(3,4,21,4);line(10,11,14,11)}
            9 -> {drawRoundRect(color,Offset(3*u,6*u),Size(18*u,14*u),CornerRadius(2*u),outline);line(4,4,10,4)}
            else -> for(i in 0..2)drawCircle(color,2*u,Offset((4+8*i)*u,12*u))
        }
    }
}
