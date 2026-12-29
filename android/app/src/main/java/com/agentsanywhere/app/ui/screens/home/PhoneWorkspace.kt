package com.agentsanywhere.app.ui.screens.home

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.agentsanywhere.app.navigation.AppDestination
import com.agentsanywhere.app.ui.designsystem.LocalAAColors
import com.composables.icons.lucide.*

internal enum class PhoneSection(val title: String, val icon: ImageVector) {
    Chats("会话", Lucide.MessageSquare),
    Board("看板", Lucide.Columns3),
    Joint("联立", Lucide.Users),
    Usage("用量", Lucide.ChartColumn),
    More("更多", Lucide.Ellipsis),
}

// The window may be much narrower than the device in split-screen. Decide after insets.
internal fun useNavigationRail(width: Int, height: Int) =
    width >= 840 || (width >= 560 && width > height)

@Composable
internal fun PhoneWorkspace(
    selected: PhoneSection,
    onSelect: (PhoneSection) -> Unit,
    showNavigation: Boolean = true,
    content: @Composable () -> Unit,
) {
    val colors = LocalAAColors.current
    BoxWithConstraints(Modifier.fillMaxSize().background(colors.canvas)) {
        val tabWidth = maxWidth / PhoneSection.entries.size
        val rail = useNavigationRail(maxWidth.value.toInt(), maxHeight.value.toInt())
        val large = LocalDensity.current.fontScale > 1.3f
        val items: @Composable () -> Unit = {
            PhoneSection.entries.forEach { item ->
                val active = selected == item
                val ink = if (active) colors.ink else colors.muted
                Column(
                    modifier = (if (rail) Modifier.fillMaxWidth() else Modifier.width(tabWidth))
                        .heightIn(min = if (large) 68.dp else 60.dp)
                        .selectable(active, role = Role.Tab) { onSelect(item) }
                        .padding(vertical = 5.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.Center,
                ) {
                    Box(
                        Modifier.size(46.dp, 28.dp).clip(RoundedCornerShape(14.dp))
                            .background(if (active) colors.ink.copy(alpha = .09f) else Color.Transparent),
                        contentAlignment = Alignment.Center,
                    ) { Icon(item.icon, contentDescription = null, tint = ink, modifier = Modifier.size(20.dp)) }
                    Text(item.title, color = ink, fontSize = 12.sp, lineHeight = 17.sp,
                        fontWeight = if (active) FontWeight.SemiBold else FontWeight.Normal,
                        maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
            }
        }
        // Keep the content in one composition position when rotating.
        Row(Modifier.fillMaxSize()) {
            if (rail && showNavigation) {
                Column(Modifier.testTag("workspace-rail").width(if (large) 88.dp else 76.dp)
                    .fillMaxHeight().background(colors.raisedSurface).verticalScroll(rememberScrollState()).selectableGroup()) { items() }
                VerticalDivider(color = colors.border)
            }
            Column(Modifier.weight(1f).fillMaxHeight()) {
                Box(Modifier.weight(1f).fillMaxWidth().testTag("workspace-body")) { content() }
                if (!rail && showNavigation) {
                    HorizontalDivider(color = colors.border)
                    Row(Modifier.testTag("workspace-tabs").fillMaxWidth().background(colors.raisedSurface).selectableGroup(),
                        horizontalArrangement = Arrangement.SpaceEvenly) { items() }
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
internal fun WorkspaceMoreSheet(
    close: () -> Unit,
    navigate: (AppDestination) -> Unit,
    settings: () -> Unit,
    scheduled: () -> Unit,
    committee: () -> Unit,
    extensions: () -> Unit,
    web: () -> Unit,
) {
    val colors = LocalAAColors.current
    ModalBottomSheet(onDismissRequest = close, containerColor = colors.raisedSurface,
        sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)) {
        Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp).padding(bottom = 12.dp)) {
            Text("更多", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold,
                color = colors.ink, modifier = Modifier.padding(start = 12.dp, bottom = 8.dp))
            @Composable fun Entry(title: String, icon: ImageVector, action: () -> Unit) {
                TextButton(onClick = { close(); action() }, modifier = Modifier.fillMaxWidth().heightIn(min = 52.dp),
                    colors = ButtonDefaults.textButtonColors(contentColor = colors.ink)) {
                    Icon(icon, null, modifier = Modifier.size(20.dp))
                    Spacer(Modifier.width(16.dp))
                    Text(title, modifier = Modifier.weight(1f), fontSize = 16.sp)
                    Icon(Lucide.ChevronRight, null, tint = colors.muted, modifier = Modifier.size(16.dp))
                }
            }
            Entry("设备", Lucide.Monitor) { navigate(AppDestination.Devices) }
            Entry("定时任务与运行时", Lucide.Clock, scheduled)
            Entry("终端", Lucide.Terminal) { navigate(AppDestination.Terminal) }
            Entry("文件", Lucide.Folder) { navigate(AppDestination.Files) }
            HorizontalDivider(color = colors.border)
            Entry("临时委员会", Lucide.Users, committee)
            Entry("MCP 与扩展", Lucide.Braces, extensions)
            Entry("网页工作台", Lucide.Globe, web)
            Entry("设置与更新", Lucide.SlidersHorizontal, settings)
        }
    }
}
