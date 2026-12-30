package com.agentsanywhere.app.nativeui

import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import kotlinx.coroutines.delay
import org.json.JSONArray

internal fun preparationSchema(configuration:J):J {
    val fields=J()
    for(option in configuration.rows("options")){
        if(option.s("category") in setOf("model","permission","effort"))continue
        val key=option.s("configId","id")
        if(key.isBlank())continue
        val field=obj("title" to option.s("name").ifBlank {key},
            "type" to if(option.s("type")=="boolean")"boolean" else "string")
        if(!option.isNull("currentValue"))field.put("default",option.get("currentValue"))
        if(option.s("type")=="select"){
            val values=option.rows("options").flatMap { if(it.has("options"))it.rows("options") else listOf(it) }
            field.put("enum",JSONArray(values.map {it.s("value")}))
            field.put("enumNames",JSONArray(values.map {it.s("name","value")}))
        }
        fields.put(key,field)
    }
    return obj("type" to "object","properties" to fields)
}

internal fun preparationRequest(view:J,model:String?,config:J?):J {
    require(view.s("kind")=="preparation" && view.id.isNotBlank())
    val state=view.getJSONObject("state")
    require(state.s("phase")=="ready")
    return obj("preparationId" to view.id,"expectedRevision" to state.getLong("revision"),
        "catalogRevision" to state.getLong("catalogRevision"),"configuration" to config,
        "selections" to obj("model" to model))
}

internal fun workflowAnswer(request:J,actionId:String,answer:J?,op:String):J =
    obj("interactionId" to request.getString("interactionId"),"requestRevision" to request.getLong("requestRevision"),
        "ownerGeneration" to request.getString("ownerGeneration"),"actionId" to actionId,
        "responseOperationId" to op,"input" to if(actionId in listOf("submit","accept"))answer else null)

private val terminalPhases=setOf("failed","rejected","cancelled","expired","outcome_unknown","consumed")
@Composable internal fun PreparedWorkspace(instance:Instance,projectId:String,choice:Selection?,
    creation:String,done:(String)->Unit,reset:()->Unit):J? {
    val service=Server.current
    val a=actions()
    var attempt by rememberSaveable {mutableIntStateOf(0)}
    val prep=rememberSaveable(attempt){operation()}
    val creating=creation.isNotBlank()
    val kind=if(creating)"creation" else "preparation"
    val prefix="/runtime-workflows"
    var view by remember(creation,prep){mutableStateOf<J?>(null)}
    var issue by remember(creation,prep){mutableStateOf("")}
    var revision by remember {mutableIntStateOf(0)}
    val currentDone by rememberUpdatedState(done)
    LaunchedEffect(prep,creation,revision){
        issue=""
        try {
            val initial=if(!creating && view==null){
                service.call("$prefix/preparations","POST",obj("connectorId" to instance.device.id,
                    "runtimeId" to instance.runtime.rid,"projectId" to projectId,"clientPreparationId" to prep))
            } else null
            val id=if(creating)creation else checkNotNull(initial ?: view).id
            var first=initial
            require(id.isNotBlank())
            while(true){
                val next=first ?: service.call("$prefix/$kind/"+id.enc(),"GET",J())
                first=null
                require(next.s("kind")==kind && next.id==id && next.s("connectorId")==instance.device.id &&
                    next.s("runtimeId")==instance.runtime.rid && next.s("projectId")==projectId)
                view=next
                val state=next.getJSONObject("state")
                if(creating && state.optBoolean("messageAccepted") && next.s("sessionId").isNotBlank()){
                    currentDone(next.s("sessionId"))
                    break
                }
                if(state.s("phase") in terminalPhases)break
                delay(if(state.s("phase")=="ready")10000L else 1500L)

            }
        } catch(e:Exception){issue=e.hint()}
    }
    val data=view
    val state=data?.optJSONObject("state")
    val phase=state?.s("phase").orEmpty()
    val stopped=phase in terminalPhases
    val ready=phase=="ready" && !creating
    val path="$prefix/$kind/"+data?.id.orEmpty().enc()
    val label=when {
        stopped -> state?.optJSONObject("failure")?.s("message").orEmpty().ifBlank {stateLabel(phase)}
        creating -> bilingual("正在创建会话…","Creating session…")
        ready -> bilingual("工作区已就绪","Workspace ready")
        else -> bilingual("正在准备工作区…","Preparing workspace…")
    }
    Note(label,if(stopped)red else dim)
    if(issue.isNotEmpty())Note(issue,red)
    Feedback(a)
    Wrap {
        Act(uiText("刷新"),enabled=!a.busy){revision++}
        if(state?.optBoolean("canCancel")==true || state?.optBoolean("canCancelInitialization")==true) {
            val op=remember(data?.id,state?.optLong("revision")){operation()}
            Act(uiText("取消"),enabled=!a.busy) { a.run {call("$path/cancel","POST",obj("operationId" to op));revision++} }
        }
        if(stopped && phase!="outcome_unknown" && (!creating || state?.opt("messageAccepted")==false)) {
            Act(uiText("重试"),enabled=!a.busy){reset();attempt++}
        }
    }
    val open=state?.rows("interactions").orEmpty().filter {it.s("status")=="open"}
    for(q in open)key(q.s("interactionId"),q.s("ownerGeneration"),q.s("requestRevision")){
        Panel {
            Heading(q.s("title"))
            if(q.s("message")!="") Note(q.s("message"))
            val meta=q.optJSONObject("metadata") ?: J()
            val dialog=J(meta.toString()).put("kind",q.s("kind"))
            val answer=RuntimeDialog(dialog,meta)
            var sent by remember { mutableStateOf(false) }
            Wrap {
                for(action in q.rows("actions"))key(action.s("actionId")){
                    val id=action.s("actionId")
                    val op=remember(answer?.toString()){operation()}
                    val valid=id !in listOf("submit","accept") || answer!=null
                    Act(action.s("label","actionId"),action.s("style")=="primary",
                        valid && !sent && !a.busy && !stopped,action.s("style")=="danger"){
                        a.run {
                            call("$path/responses","POST",workflowAnswer(q,id,answer,op))
                            sent=true
                            revision++
                        }
                    }
                }
            }
        }
    }
    if(!ready || state==null || open.isNotEmpty() || issue!="" || a.busy)return null
    val models=state.optJSONObject("catalog")?.options().orEmpty()
    var selected by remember(prep,state.s("catalogRevision")){mutableStateOf(
        models.find {it.id==choice?.model}?.pick(choice?.effort.orEmpty()))}
    if(models.isNotEmpty())ModelChoice(models,selected){selected=it}
    val config=state.optJSONObject("configuration")
    val values=if(config==null)null else key(prep,state.s("catalogRevision")){SchemaFields(preparationSchema(config))}
    val selection=selected
    if(config!=null && values==null || state.isNull("catalogRevision") || state.isNull("revision") ||
        models.isNotEmpty() && (selection==null || selection.id.isEmpty() ||
        models.none {it.id==selection.model && it.pick(selection.effort)==selection}))return null
    return preparationRequest(data,selection?.id,values)
}
