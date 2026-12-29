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

import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.ui.graphics.drawscope.drawIntoCanvas
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.platform.LocalDensity
import org.commonmark.ext.gfm.tables.*
import org.commonmark.parser.Parser
import org.commonmark.node.Node
import org.commonmark.node.FencedCodeBlock
import ru.noties.jlatexmath.JLatexMathAndroid
import ru.noties.jlatexmath.JLatexMathDrawable

private val tableParser=Parser.builder().includeSourceSpans(org.commonmark.parser.IncludeSourceSpans.BLOCKS)
    .extensions(listOf(TablesExtension.create())).build()
private fun Node.nodes()=generateSequence(firstChild){it.next}
internal sealed interface ReplyPart {
    data class Paragraph(val value:String):ReplyPart
    data class Formula(val value:String):ReplyPart
    data class Grid(val rows:List<List<androidx.compose.ui.text.AnnotatedString>>):ReplyPart
}
private val mathPattern=Regex("""(?s)\$\$(.+?)\$\$|\\\[(.+?)\\\]|\\\((.+?)\\\)|(?<![\\\d])\$([^\s$][^$\n]*?)\$(?!\d)""")
internal fun parts(text:String):List<ReplyPart> {
    if(text.length>64000 || !text.contains('|') && !text.contains('$') && !text.contains("\\[") && !text.contains("\\("))return emptyList()
    return runCatching {
        val root=tableParser.parse(text)
        val lines=text.lines()
        val result=mutableListOf<ReplyPart>()
        for(block in root.nodes()){
            if(block is TableBlock){
                val rows=block.nodes().flatMap {it.nodes()}.filterIsInstance<TableRow>().map {row->
                    row.nodes().map {cell->androidx.compose.ui.text.buildAnnotatedString {render(cell)}}.toList()
                }.toList()
                if(rows.isNotEmpty())result+=ReplyPart.Grid(rows)
                continue
            }
            val spans=block.sourceSpans
            if(spans.isEmpty())return emptyList()
            val raw=lines.subList(spans.first().lineIndex,spans.last().lineIndex+1).joinToString("\n")
            if(block is FencedCodeBlock || raw.contains('\u0060')){result+=ReplyPart.Paragraph(raw);continue}
            var offset=0
            for(match in mathPattern.findAll(raw)){
                val value=match.groupValues.drop(1).firstOrNull {it.isNotBlank()} ?: continue
                if(value.length>1024 || result.size>120)continue
                if(match.range.first>offset)result+=ReplyPart.Paragraph(raw.substring(offset,match.range.first))
                result+=ReplyPart.Formula(value.trim())
                offset=match.range.last+1
            }
            if(offset<raw.length)result+=ReplyPart.Paragraph(raw.substring(offset))
        }
        if(result.none {it !is ReplyPart.Paragraph})emptyList() else result
    }.getOrDefault(emptyList())
}
private val mathLock=Any()
@Composable private fun Formula(value:String) {
    val context=LocalContext.current.applicationContext
    val color=ink.toArgb()
    val density=LocalDensity.current
    val px=with(density){16.sp.toPx()}
    val formula=value
    val drawable by produceState<JLatexMathDrawable?>(null,value,color,px) {
        this.value=withContext(Dispatchers.Default) {
            if(formula.length>1024 || Regex("""\\(include|input|def|newcommand|renewcommand|href|url|scalebox|resizebox|rule)""").containsMatchIn(formula))null
            else synchronized(mathLock) {
                runCatching {
                    JLatexMathAndroid.init(context)
                    JLatexMathDrawable.builder(formula).textSize(px).color(color).build()
                }.getOrNull()?.takeIf {it.intrinsicWidth in 1..12000 && it.intrinsicHeight in 1..4096}
            }
        }
    }
    Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(vertical=5.dp)){
        val item=drawable
        if(item==null)Text(value) else Canvas(with(density){Modifier.size(item.intrinsicWidth.toDp(),item.intrinsicHeight.toDp())}){
            drawIntoCanvas {canvas->item.setBounds(0,0,item.intrinsicWidth,item.intrinsicHeight);item.draw(canvas.nativeCanvas)}
        }
    }
}
@Composable internal fun RichReply(chunks:List<ReplyPart>) {
    chunks.forEach {chunk->when(chunk){
        is ReplyPart.Paragraph->SelectionContainer {Text(remember(chunk){replyText(chunk.value)})}
        is ReplyPart.Formula->Formula(chunk.value)
        is ReplyPart.Grid->Column(Modifier.horizontalScroll(rememberScrollState()).padding(vertical=8.dp)){
            chunk.rows.forEachIndexed {row,cells->
                Row(Modifier.height(IntrinsicSize.Min)){
                    cells.forEach {cell->
                        Box(Modifier.width(155.dp).fillMaxHeight().background(if(row==0)line else paper).border(0.5.dp,dim.copy(alpha=.2f)).padding(9.dp)){
                            SelectionContainer {Text(cell,fontSize=13.sp,fontWeight=if(row==0)FontWeight.Bold else FontWeight.Normal)}
                        }
                    }
                }
            }
        }
    }}
}
