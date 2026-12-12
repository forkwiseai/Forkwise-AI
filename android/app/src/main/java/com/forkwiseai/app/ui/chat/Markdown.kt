package com.forkwiseai.app.ui.chat

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.ContentCopy
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.LinkAnnotation
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextLinkStyles
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.style.TextDirection
import androidx.compose.ui.text.withLink
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp
import com.forkwiseai.app.R
import com.forkwiseai.app.ui.theme.extra
import kotlinx.coroutines.delay

/** The direction a piece of text reads in, from its first letter: English in a Persian app stays left-to-right. */
fun directionOf(text: String): androidx.compose.ui.unit.LayoutDirection {
    for (char in text) {
        if (!char.isLetter()) continue
        val block = Character.UnicodeBlock.of(char)
        val rtl = block == Character.UnicodeBlock.ARABIC || block == Character.UnicodeBlock.HEBREW ||
            block == Character.UnicodeBlock.ARABIC_PRESENTATION_FORMS_A || block == Character.UnicodeBlock.ARABIC_PRESENTATION_FORMS_B ||
            block == Character.UnicodeBlock.ARABIC_SUPPLEMENT || block == Character.UnicodeBlock.ARABIC_EXTENDED_A
        return if (rtl) androidx.compose.ui.unit.LayoutDirection.Rtl else androidx.compose.ui.unit.LayoutDirection.Ltr
    }
    return androidx.compose.ui.unit.LayoutDirection.Ltr
}

@Composable
fun Directed(text: String, content: @Composable () -> Unit) {
    androidx.compose.runtime.CompositionLocalProvider(androidx.compose.ui.platform.LocalLayoutDirection provides directionOf(text), content = content)
}

sealed class Block {
    data class Heading(val level: Int, val text: String) : Block()
    data class Paragraph(val text: String) : Block()
    data class Code(val language: String, val code: String, val open: Boolean) : Block()
    data class Quote(val text: String) : Block()
    data class Item(val depth: Int, val marker: String, val text: String, val checked: Boolean?) : Block()
    data class Table(val header: List<String>, val rows: List<List<String>>) : Block()
    data object Rule : Block()
}

private val ordered = Regex("^(\\s*)(\\d+)[.)]\\s+(.*)$")
private val bullet = Regex("^(\\s*)[-*+]\\s+(.*)$")
private val heading = Regex("^(#{1,6})\\s+(.*)$")
private val tableDivider = Regex("^\\s*\\|?\\s*:?-{2,}:?\\s*(\\|\\s*:?-{2,}:?\\s*)*\\|?\\s*$")

/** Splits Markdown into blocks. Tolerates text that is still streaming in (an open code fence stays code). */
fun parseBlocks(source: String): List<Block> {
    val blocks = mutableListOf<Block>()
    val lines = source.replace("\r\n", "\n").split("\n")
    var index = 0
    val paragraph = StringBuilder()
    fun flush() {
        if (paragraph.isNotBlank()) blocks.add(Block.Paragraph(paragraph.toString().trim()))
        paragraph.clear()
    }
    while (index < lines.size) {
        val line = lines[index]
        val trimmed = line.trim()
        when {
            trimmed.startsWith("```") || trimmed.startsWith("~~~") -> {
                flush()
                val fence = trimmed.take(3)
                val language = trimmed.drop(3).trim()
                val body = StringBuilder()
                index++
                var closed = false
                while (index < lines.size) {
                    if (lines[index].trim().startsWith(fence)) { closed = true; break }
                    if (body.isNotEmpty()) body.append('\n')
                    body.append(lines[index])
                    index++
                }
                blocks.add(Block.Code(language, body.toString(), !closed))
            }
            trimmed.isEmpty() -> flush()
            heading.matches(trimmed) -> {
                flush()
                val match = heading.find(trimmed)!!
                blocks.add(Block.Heading(match.groupValues[1].length, match.groupValues[2].trimEnd('#', ' ')))
            }
            trimmed == "---" || trimmed == "***" || trimmed == "___" -> { flush(); blocks.add(Block.Rule) }
            trimmed.startsWith(">") -> {
                flush()
                val quote = StringBuilder()
                while (index < lines.size && lines[index].trim().startsWith(">")) {
                    if (quote.isNotEmpty()) quote.append('\n')
                    quote.append(lines[index].trim().removePrefix(">").trimStart())
                    index++
                }
                blocks.add(Block.Quote(quote.toString()))
                continue
            }
            trimmed.startsWith("|") && index + 1 < lines.size && tableDivider.matches(lines[index + 1]) -> {
                flush()
                val header = cells(trimmed)
                index += 2
                val rows = mutableListOf<List<String>>()
                while (index < lines.size && lines[index].trim().startsWith("|")) {
                    rows.add(cells(lines[index].trim()))
                    index++
                }
                blocks.add(Block.Table(header, rows))
                continue
            }
            bullet.matches(line) -> {
                flush()
                val match = bullet.find(line)!!
                var text = match.groupValues[2]
                var checked: Boolean? = null
                if (text.startsWith("[ ] ")) { checked = false; text = text.drop(4) }
                else if (text.startsWith("[x] ", true)) { checked = true; text = text.drop(4) }
                blocks.add(Block.Item(match.groupValues[1].length / 2, "•", text, checked))
            }
            ordered.matches(line) -> {
                flush()
                val match = ordered.find(line)!!
                blocks.add(Block.Item(match.groupValues[1].length / 2, match.groupValues[2] + ".", match.groupValues[3], null))
            }
            else -> {
                val last = blocks.lastOrNull()
                if (paragraph.isEmpty() && last is Block.Item && line.startsWith("  ")) {
                    blocks[blocks.size - 1] = last.copy(text = last.text + " " + trimmed)
                } else {
                    if (paragraph.isNotEmpty()) paragraph.append('\n')
                    paragraph.append(line)
                }
            }
        }
        index++
    }
    flush()
    return blocks
}

private fun cells(row: String): List<String> = row.trim().removePrefix("|").removeSuffix("|").split("|").map { it.trim() }

/** Bold, italic, strike, `code` and links. */
@Composable
fun inline(text: String, codeColor: Color = extra.codeBackground): AnnotatedString {
    val link = TextLinkStyles(SpanStyle(color = extra.accent, textDecoration = TextDecoration.Underline))
    return remember(text, codeColor) { buildInline(text, codeColor, link) }
}

private fun buildInline(text: String, codeColor: Color, link: TextLinkStyles): AnnotatedString = buildAnnotatedString {
    var index = 0
    fun plain(until: Int) {
        append(text.substring(index, until))
        index = until
    }
    while (index < text.length) {
        val rest = text.substring(index)
        when {
            rest.startsWith("`") -> {
                val end = text.indexOf('`', index + 1)
                if (end < 0) { plain(text.length); continue }
                withStyle(SpanStyle(fontFamily = FontFamily.Monospace, background = codeColor, fontSize = 0.9.em)) { append(" " + text.substring(index + 1, end) + " ") }
                index = end + 1
            }
            rest.startsWith("**") || rest.startsWith("__") -> {
                val mark = rest.take(2)
                val end = text.indexOf(mark, index + 2)
                if (end < 0) { plain(index + 2); continue }
                withStyle(SpanStyle(fontWeight = FontWeight.SemiBold)) { append(buildInline(text.substring(index + 2, end), codeColor, link)) }
                index = end + 2
            }
            rest.startsWith("~~") -> {
                val end = text.indexOf("~~", index + 2)
                if (end < 0) { plain(index + 2); continue }
                withStyle(SpanStyle(textDecoration = TextDecoration.LineThrough)) { append(text.substring(index + 2, end)) }
                index = end + 2
            }
            (rest.startsWith("*") || rest.startsWith("_")) && rest.length > 2 && !rest[1].isWhitespace() -> {
                val mark = rest[0]
                val end = text.indexOf(mark, index + 1)
                val wordInside = mark == '_' && index > 0 && text[index - 1].isLetterOrDigit()
                if (end < 0 || wordInside) { plain(index + 1); continue }
                withStyle(SpanStyle(fontStyle = FontStyle.Italic)) { append(text.substring(index + 1, end)) }
                index = end + 1
            }
            rest.startsWith("[") -> {
                val close = text.indexOf("](", index)
                val end = if (close > 0) text.indexOf(')', close) else -1
                if (close < 0 || end < 0 || text.substring(index, close).contains('\n')) { plain(index + 1); continue }
                val label = text.substring(index + 1, close)
                val url = text.substring(close + 2, end).trim()
                withLink(LinkAnnotation.Url(url, link)) { append(label) }
                index = end + 1
            }
            rest.startsWith("http://") || rest.startsWith("https://") -> {
                var end = index
                while (end < text.length && !text[end].isWhitespace() && text[end] != ')' && text[end] != '>') end++
                while (end > index && text[end - 1] in ".,;:!?\"'") end--
                val url = text.substring(index, end)
                withLink(LinkAnnotation.Url(url, link)) { append(url) }
                index = end
            }
            else -> {
                var next = index + 1
                while (next < text.length && text[next] !in "`*_~[h") next++
                plain(next)
            }
        }
    }
}

val bodyStyle: TextStyle
    @Composable get() = MaterialTheme.typography.bodyLarge.copy(lineHeight = 26.sp, textDirection = TextDirection.Content)

@Composable
fun Markdown(text: String, modifier: Modifier = Modifier, color: Color = MaterialTheme.colorScheme.onSurface) {
    val blocks = remember(text) { parseBlocks(text) }
    Column(modifier, verticalArrangement = Arrangement.spacedBy(10.dp)) {
        blocks.forEach { block -> BlockView(block, color) }
    }
}

@Composable
private fun BlockView(block: Block, color: Color) {
    val style = bodyStyle.copy(color = color)
    when (block) {
        is Block.Paragraph -> Text(inline(block.text), style = style)
        is Block.Heading -> Text(
            inline(block.text),
            style = when (block.level) {
                1 -> MaterialTheme.typography.titleLarge
                2 -> MaterialTheme.typography.titleMedium.copy(fontSize = 18.sp)
                else -> MaterialTheme.typography.titleSmall.copy(fontSize = 16.sp)
            }.copy(fontWeight = FontWeight.SemiBold, color = color, textDirection = TextDirection.Content),
            modifier = Modifier.padding(top = if (block.level <= 2) 6.dp else 2.dp),
        )
        is Block.Item -> Directed(block.text) { Row(Modifier.fillMaxWidth().padding(start = (block.depth * 18).dp)) {
            val marker = when (block.checked) {
                true -> "☑"
                false -> "☐"
                null -> block.marker
            }
            Text(marker, style = style.copy(color = if (block.marker == "•") extra.subtle else color), modifier = Modifier.widthIn(min = 22.dp).padding(end = 6.dp))
            Text(inline(block.text), style = style, modifier = Modifier.weight(1f))
        } }
        is Block.Quote -> Directed(block.text) { Row(Modifier.fillMaxWidth().height(IntrinsicSize.Min)) {
            Box(Modifier.width(3.dp).fillMaxHeight().clip(RoundedCornerShape(2.dp)).background(MaterialTheme.colorScheme.outline))
            Spacer(Modifier.width(12.dp))
            Text(inline(block.text), style = style.copy(color = extra.subtle))
        } }
        is Block.Code -> Directed("a") { CodeBlock(block.language, block.code) }
        is Block.Table -> Directed(block.header.joinToString(" ") + " " + block.rows.firstOrNull().orEmpty().joinToString(" ")) { TableView(block, style) }
        Block.Rule -> HorizontalDivider(Modifier.padding(vertical = 6.dp), color = MaterialTheme.colorScheme.outlineVariant)
    }
}

@Composable
fun CodeBlock(language: String, code: String) {
    val clipboard = LocalClipboardManager.current
    var copied by remember { mutableStateOf(false) }
    LaunchedEffect(copied) {
        if (copied) { delay(1600); copied = false }
    }
    Column(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(14.dp))
            .background(extra.codeBackground)
            .border(0.6.dp, MaterialTheme.colorScheme.outlineVariant, RoundedCornerShape(14.dp)),
    ) {
        Row(Modifier.fillMaxWidth().padding(start = 14.dp, end = 2.dp), verticalAlignment = Alignment.CenterVertically) {
            Text(language.ifBlank { "code" }, style = MaterialTheme.typography.labelMedium, color = extra.subtle, modifier = Modifier.weight(1f))
            IconButton(onClick = { clipboard.setText(AnnotatedString(code)); copied = true }) {
                Icon(if (copied) Icons.Rounded.Check else Icons.Rounded.ContentCopy, stringResource(if (copied) R.string.copied else R.string.copy), tint = extra.subtle, modifier = Modifier.size(18.dp))
            }
        }
        SelectionContainer {
            Text(
                code,
                style = TextStyle(fontFamily = FontFamily.Monospace, fontSize = 13.sp, lineHeight = 20.sp, color = MaterialTheme.colorScheme.onSurface, textDirection = TextDirection.Ltr),
                softWrap = false,
                modifier = Modifier.horizontalScroll(rememberScrollState()).padding(start = 14.dp, end = 14.dp, bottom = 14.dp),
            )
        }
    }
}

@Composable
private fun TableView(table: Block.Table, style: TextStyle) {
    val columns = maxOf(table.header.size, table.rows.maxOfOrNull { it.size } ?: 0)
    Box(
        Modifier
            .clip(RoundedCornerShape(12.dp))
            .border(0.6.dp, MaterialTheme.colorScheme.outline, RoundedCornerShape(12.dp))
            .horizontalScroll(rememberScrollState()),
    ) {
        Column {
            listOf(table.header).plus(table.rows).forEachIndexed { rowIndex, row ->
                Row(Modifier.background(if (rowIndex == 0) MaterialTheme.colorScheme.surfaceContainerHigh else Color.Transparent)) {
                    for (column in 0 until columns) {
                        Text(
                            inline(row.getOrElse(column) { "" }),
                            style = style.copy(fontSize = 14.sp, lineHeight = 20.sp, fontWeight = if (rowIndex == 0) FontWeight.SemiBold else FontWeight.Normal),
                            modifier = Modifier.widthIn(min = 90.dp, max = 260.dp).padding(horizontal = 12.dp, vertical = 9.dp),
                        )
                    }
                }
                if (rowIndex < table.rows.size) HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant, thickness = 0.6.dp)
            }
        }
    }
}
