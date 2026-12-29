package com.agentsanywhere.app.ui.screens.home

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.requiredSize
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.dp
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], qualifiers = "w960dp-h960dp-mdpi")
class PhoneWorkspaceTest {
    @get:Rule val compose = createComposeRule()

    @Test fun mate80WindowRotatesAndResizesWithoutLosingSelection() {
        var width by mutableIntStateOf(400)
        var height by mutableIntStateOf(885)
        compose.setContent {
            var selected by remember { mutableStateOf(PhoneSection.Chats) }
            Box(Modifier.requiredSize(width.dp, height.dp)) {
                PhoneWorkspace(selected, { selected = it }) { Text("当前" + selected.title) }
            }
        }
        compose.onNodeWithTag("workspace-tabs").assertIsDisplayed()
        compose.onNodeWithText("看板").performClick()
        compose.onNodeWithText("当前看板").assertExists()
        compose.runOnIdle { width = 885; height = 400 }
        compose.onNodeWithTag("workspace-rail").assertIsDisplayed()
        compose.onNodeWithTag("workspace-tabs").assertDoesNotExist()
        compose.onNodeWithText("看板").assertIsSelected()
        compose.runOnIdle { width = 360; height = 300 }
        compose.onNodeWithTag("workspace-tabs").assertIsDisplayed()
        compose.onNodeWithText("当前看板").assertIsDisplayed()
    }

    @Test fun compactWindowWithLargeTextHasFiveTouchTargets() {
        compose.setContent {
            CompositionLocalProvider(LocalDensity provides Density(1f, 1.5f)) {
                Box(Modifier.requiredSize(320.dp, 480.dp)) {
                    PhoneWorkspace(PhoneSection.Chats, {}) { Text("工作区") }
                }
            }
        }
        PhoneSection.entries.forEach {
            compose.onNodeWithText(it.title).assertIsDisplayed().assertHasClickAction()
                .assertHeightIsAtLeast(48.dp).assertWidthIsAtLeast(48.dp)
        }
    }

    @Test fun longDraftWithShortKeyboardViewportKeepsSendAndAttachmentReachable() {
        var sent = false
        compose.setContent {
            CompositionLocalProvider(LocalDensity provides Density(1f, 1.5f)) {
                Box(Modifier.requiredSize(320.dp, 126.dp)) {
                    com.agentsanywhere.app.ui.screens.sessiondetail.MessageComposer(
                        darkMode = false, draft = "长消息".repeat(300), onDraftChange = {},
                        takeoverEnabled = false, takeoverBusy = false, inputEnabled = true,
                        attachmentsEnabled = true, canSend = true, sending = false,
                        showInterrupt = false, interrupting = false, placeholder = "", attachments = emptyList(),
                        onToggleTakeover = {}, onPickPhoto = {}, onPickFile = {}, onOpenCamera = {},
                        onRemoveAttachment = {}, onRetryAttachment = {}, onPreviewAttachment = {},
                        onReadOnlyClick = {}, onSend = { sent = true }, onInterrupt = {},
                    )
                }
            }
        }
        compose.onNodeWithContentDescription("添加附件").assertIsDisplayed().assertHeightIsAtLeast(48.dp)
        compose.onNodeWithContentDescription("发送消息").assertIsDisplayed().assertHeightIsAtLeast(48.dp).performClick()
        compose.runOnIdle { check(sent) }
    }
}
