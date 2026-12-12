package com.forkwiseai.app.ui.chat

import android.net.Uri
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.AutoAwesome
import androidx.compose.material.icons.rounded.Build
import androidx.compose.material.icons.rounded.CameraAlt
import androidx.compose.material.icons.rounded.Checklist
import androidx.compose.material.icons.rounded.Code
import androidx.compose.material.icons.rounded.Description
import androidx.compose.material.icons.rounded.EditNote
import androidx.compose.material.icons.rounded.FolderOpen
import androidx.compose.material.icons.rounded.Groups
import androidx.compose.material.icons.automirrored.rounded.HelpOutline
import androidx.compose.material.icons.rounded.Image
import androidx.compose.material.icons.rounded.Language
import androidx.compose.material.icons.rounded.Movie
import androidx.compose.material.icons.automirrored.rounded.NoteAdd
import androidx.compose.material.icons.rounded.Psychology
import androidx.compose.material.icons.rounded.Schedule
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material.icons.rounded.Terminal
import androidx.compose.material.icons.rounded.TravelExplore
import androidx.compose.material.icons.rounded.Visibility
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.res.stringResource
import com.forkwiseai.app.R
import com.forkwiseai.app.data.str
import kotlinx.serialization.json.JsonObject

data class Described(val icon: ImageVector, val verb: String, val target: String)

private fun shortPath(path: String): String = path.trimEnd('/').substringAfterLast('/').ifBlank { path }
private fun host(url: String): String = runCatching { Uri.parse(url).host?.removePrefix("www.") }.getOrNull() ?: url

/** A tool call in plain words: "Edited App.kt", "Searched the web for …". */
@Composable
fun describe(name: String, args: JsonObject): Described {
    val path = shortPath(args.str("path"))
    return when (name) {
        "read_file" -> Described(Icons.Rounded.Description, stringResource(R.string.t_read), path)
        "write_file" -> Described(Icons.AutoMirrored.Rounded.NoteAdd, stringResource(R.string.t_wrote), path)
        "edit_file", "multi_edit" -> Described(Icons.Rounded.EditNote, stringResource(R.string.t_edited), path)
        "list_dir" -> Described(Icons.Rounded.FolderOpen, stringResource(R.string.t_looked_through), path.ifBlank { stringResource(R.string.t_the_project) })
        "glob" -> Described(Icons.Rounded.Search, stringResource(R.string.t_found_files), args.str("pattern"))
        "grep" -> Described(Icons.Rounded.Search, stringResource(R.string.t_searched_code), args.str("pattern"))
        "code" -> Described(Icons.Rounded.Code, stringResource(R.string.t_code), args.str("query").ifBlank { args.str("symbol") })
        "bash" -> Described(Icons.Rounded.Terminal, stringResource(if (args.str("run_in_background") == "true") R.string.t_started else R.string.t_ran), args.str("description").ifBlank { args.str("command") })
        "job_output" -> Described(Icons.Rounded.Terminal, stringResource(R.string.t_checked), stringResource(R.string.t_a_command))
        "kill_job" -> Described(Icons.Rounded.Terminal, stringResource(R.string.t_stopped), stringResource(R.string.t_a_command))
        "monitor" -> Described(Icons.Rounded.Schedule, stringResource(R.string.t_watched), args.str("until").ifBlank { stringResource(R.string.t_a_command) })
        "advisor" -> Described(Icons.Rounded.Psychology, stringResource(R.string.t_advisor), args.str("question"))
        "preview" -> Described(Icons.Rounded.Visibility, stringResource(R.string.t_preview), "")
        "screenshot" -> Described(Icons.Rounded.CameraAlt, stringResource(R.string.t_looked_at), host(args.str("url")))
        "web_search" -> Described(Icons.Rounded.Language, stringResource(R.string.t_web), args.str("query"))
        "research" -> Described(Icons.Rounded.TravelExplore, stringResource(R.string.t_research), args.str("question").ifBlank { args.str("query") })
        "fetch_url", "web_fetch", "read_url" -> Described(Icons.Rounded.Language, stringResource(R.string.t_read), host(args.str("url")))
        "browser" -> Described(Icons.Rounded.Language, stringResource(R.string.t_browser), host(args.str("url")).ifBlank { args.str("action") })
        "github" -> Described(Icons.Rounded.Code, stringResource(R.string.t_github), args.str("action").ifBlank { args.str("repo") })
        "todo_write", "todos" -> Described(Icons.Rounded.Checklist, stringResource(R.string.t_tasks), "")
        "ask_user" -> Described(Icons.AutoMirrored.Rounded.HelpOutline, stringResource(R.string.t_asked), args.str("question"))
        "use_skill" -> Described(Icons.Rounded.AutoAwesome, stringResource(R.string.t_skill), args.str("name"))
        "remember", "memory" -> Described(Icons.Rounded.Psychology, stringResource(R.string.t_memory), "")
        "generate_image", "image" -> Described(Icons.Rounded.Image, stringResource(R.string.t_image), args.str("prompt"))
        "make_video", "video", "motion" -> Described(Icons.Rounded.Movie, stringResource(R.string.t_video), args.str("title").ifBlank { args.str("prompt") })
        "agent", "task", "subagent", "batch" -> Described(Icons.Rounded.Groups, stringResource(R.string.t_helper), args.str("description").ifBlank { args.str("prompt") })
        "schedule" -> Described(Icons.Rounded.Schedule, stringResource(R.string.t_scheduled), args.str("name"))
        else -> Described(Icons.Rounded.Build, stringResource(R.string.t_used), name.replace('_', ' '))
    }
}
