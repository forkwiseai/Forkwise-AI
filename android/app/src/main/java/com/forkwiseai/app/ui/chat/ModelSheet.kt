package com.forkwiseai.app.ui.chat

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.forkwiseai.app.R
import com.forkwiseai.app.data.Account
import com.forkwiseai.app.data.Model
import com.forkwiseai.app.ui.components.Badge
import com.forkwiseai.app.ui.components.haptic
import com.forkwiseai.app.ui.theme.extra

/** Pick the model and how hard it thinks. Models that can't answer right now say why. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ModelSheet(selected: String, effort: String, onPick: (String) -> Unit, onEffort: (String) -> Unit, onDismiss: () -> Unit) {
    val models by Account.models.collectAsStateWithLifecycle()
    var query by remember { mutableStateOf("") }
    val tap = haptic()
    val shown = models.filter { query.isBlank() || it.label.contains(query, true) || it.vendorLabel.contains(query, true) }
    ModalBottomSheet(onDismissRequest = onDismiss, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true), containerColor = MaterialTheme.colorScheme.surfaceContainerLow) {
        Column(Modifier.navigationBarsPadding()) {
            Text(stringResource(R.string.choose_model), style = MaterialTheme.typography.titleMedium, modifier = Modifier.padding(horizontal = 20.dp))
            Spacer(Modifier.size(12.dp))
            if (models.size > 8) {
                OutlinedTextField(
                    value = query,
                    onValueChange = { query = it },
                    placeholder = { Text(stringResource(R.string.search_models)) },
                    leadingIcon = { Icon(Icons.Rounded.Search, null) },
                    singleLine = true,
                    shape = RoundedCornerShape(14.dp),
                    modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp),
                    colors = OutlinedTextFieldDefaults.colors(focusedBorderColor = MaterialTheme.colorScheme.onSurface, unfocusedBorderColor = MaterialTheme.colorScheme.outline),
                )
                Spacer(Modifier.size(8.dp))
            }
            LazyColumn(Modifier.heightIn(max = 460.dp)) {
                items(shown, key = { it.key }) { model ->
                    ModelRow(model, model.key == selected) { tap(); onPick(model.key) }
                }
            }
            Text(stringResource(R.string.thinking), style = MaterialTheme.typography.labelLarge, color = extra.subtle, modifier = Modifier.padding(start = 20.dp, top = 16.dp, bottom = 8.dp))
            val levels = listOf("" to R.string.effort_auto, "low" to R.string.effort_low, "medium" to R.string.effort_medium, "high" to R.string.effort_high)
            SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth().padding(horizontal = 16.dp).padding(bottom = 20.dp)) {
                levels.forEachIndexed { index, (value, label) ->
                    SegmentedButton(
                        selected = effort == value,
                        onClick = { tap(); onEffort(value) },
                        shape = SegmentedButtonDefaults.itemShape(index, levels.size),
                        colors = SegmentedButtonDefaults.colors(activeContainerColor = MaterialTheme.colorScheme.primary, activeContentColor = MaterialTheme.colorScheme.onPrimary),
                        icon = {},
                    ) { Text(stringResource(label)) }
                }
            }
        }
    }
}

@Composable
private fun ModelRow(model: Model, selected: Boolean, onClick: () -> Unit) {
    Row(
        Modifier
            .fillMaxWidth()
            .padding(horizontal = 10.dp)
            .clip(RoundedCornerShape(14.dp))
            .background(if (selected) MaterialTheme.colorScheme.surfaceContainerHigh else MaterialTheme.colorScheme.surfaceContainerLow)
            .clickable(onClick = onClick)
            .padding(horizontal = 12.dp, vertical = 12.dp)
            .alpha(if (model.available) 1f else 0.6f),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(model.label, style = MaterialTheme.typography.bodyLarge)
                if (model.own) {
                    Spacer(Modifier.width(8.dp))
                    Badge(stringResource(R.string.your_api), extra.accent)
                }
                if (!model.available && model.unavailableLabel.isNotBlank()) {
                    Spacer(Modifier.width(8.dp))
                    Badge(model.unavailableLabel, extra.warning)
                }
            }
            val details = buildList {
                if (model.vendorLabel.isNotBlank()) add(model.vendorLabel)
                if (model.context > 0) add(stringResource(R.string.context_size, (model.context / 1000).toInt()))
                if (model.vision) add(stringResource(R.string.reads_images))
            }.joinToString(" · ")
            if (details.isNotBlank()) Text(details, style = MaterialTheme.typography.bodySmall, color = extra.subtle)
            if (!model.available && model.unavailableText.isNotBlank()) Text(model.unavailableText, style = MaterialTheme.typography.bodySmall, color = extra.warning)
        }
        if (selected) Icon(Icons.Rounded.Check, null, tint = MaterialTheme.colorScheme.onSurface, modifier = Modifier.size(20.dp))
    }
}
