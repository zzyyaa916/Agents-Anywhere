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

import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.style.TextDecoration
import org.commonmark.parser.Parser
import org.commonmark.node.*

internal fun coloredDiff(text:String)=buildAnnotatedString {
    text.lineSequence().forEachIndexed {i,line->
        if(i!=0)append("\n")
        val color=when {
            line.startsWith("@@")->Color(0xff6681dc)
            line.startsWith("+")->Color(0xff159869)
            line.startsWith("-")->Color(0xffd94d47)
            else->Color.Unspecified
        }
        withStyle(SpanStyle(color=color)){append(line)}
    }
}
private val markdown=Parser.builder().build()
internal fun AnnotatedString.Builder.render(node:Node) {
    fun children() {
        var child=node.firstChild
        while(child!=null){
            render(child)
            child=child.next
        }
    }
    val mono=SpanStyle(fontFamily=FontFamily.Monospace,background=Color(0x16838590))
    when(node){
        is org.commonmark.node.Text -> append(node.literal)
        is HardLineBreak,is SoftLineBreak -> append("\n")
        is StrongEmphasis -> withStyle(SpanStyle(fontWeight=FontWeight.Bold)){children()}
        is Emphasis -> withStyle(SpanStyle(fontStyle=FontStyle.Italic)){children()}
        is org.commonmark.node.Heading -> withStyle(SpanStyle(fontWeight=FontWeight.Bold,fontSize=(20-node.level.coerceAtMost(4)).sp)){children()}
        is FencedCodeBlock -> withStyle(mono){append(node.literal.trimEnd('\n'))}
        is IndentedCodeBlock -> withStyle(mono){append(node.literal.trimEnd('\n'))}
        is Code -> withStyle(mono){append(node.literal)}
        is HtmlInline -> append(node.literal)
        is HtmlBlock -> append(node.literal)
        is ThematicBreak -> append("────────")
        is Link -> {
            withStyle(SpanStyle(textDecoration=TextDecoration.Underline)){children()}
            append(" ("+node.destination+")")
        }
        is org.commonmark.node.Image -> {append(uiText("[图片] "));children()}
        is BlockQuote -> {append("│ ");children()}
        is org.commonmark.node.ListItem -> {
            val list=node.parent
            if(list is OrderedList) {
                var i=list.startNumber
                var prev=node.previous
                while(prev!=null){i++;prev=prev.previous}
                append(i.toString()+". ")
            } else append("• ")
            children()
        }
        else -> children()
    }
    if(node is Block && node.next!=null)append(if(node is Paragraph && node.parent is Document)"\n\n" else "\n")
}
internal fun replyText(text:String):AnnotatedString {
    if(text.length>128000)return AnnotatedString(text)
    return try {buildAnnotatedString {render(markdown.parse(text))}}
        catch(_:StackOverflowError){AnnotatedString(text)}
        catch(_:Exception){AnnotatedString(text)}
}
internal fun shareBody(reply:String?):J {
    return shareItems(listOfNotNull(reply))
}
internal fun shareItems(ids:List<String>):J {
    require(ids.none {it.isBlank()})
    return obj("scope" to if(ids.isEmpty())"session" else "message","itemIds" to JSONArray(ids.distinct()))
}
