package com.forkwiseai.app.ui.chat

import com.forkwiseai.app.ui.components.Lc
import android.net.Uri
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
        "read_file" -> Described(Lc.Description, stringResource(R.string.t_read), path)
        "write_file" -> Described(Lc.NoteAdd, stringResource(R.string.t_wrote), path)
        "edit_file", "multi_edit" -> Described(Lc.EditNote, stringResource(R.string.t_edited), path)
        "list_dir" -> Described(Lc.FolderOpen, stringResource(R.string.t_looked_through), path.ifBlank { stringResource(R.string.t_the_project) })
        "glob" -> Described(Lc.Search, stringResource(R.string.t_found_files), args.str("pattern"))
        "grep" -> Described(Lc.Search, stringResource(R.string.t_searched_code), args.str("pattern"))
        "code" -> Described(Lc.Code, stringResource(R.string.t_code), args.str("query").ifBlank { args.str("symbol") })
        "bash" -> Described(Lc.Terminal, stringResource(if (args.str("run_in_background") == "true") R.string.t_started else R.string.t_ran), args.str("description").ifBlank { args.str("command") })
        "job_output" -> Described(Lc.Terminal, stringResource(R.string.t_checked), stringResource(R.string.t_a_command))
        "kill_job" -> Described(Lc.Terminal, stringResource(R.string.t_stopped), stringResource(R.string.t_a_command))
        "monitor" -> Described(Lc.Schedule, stringResource(R.string.t_watched), args.str("until").ifBlank { stringResource(R.string.t_a_command) })
        "advisor" -> Described(Lc.Psychology, stringResource(R.string.t_advisor), args.str("question"))
        "preview" -> Described(Lc.Visibility, stringResource(R.string.t_preview), "")
        "screenshot" -> Described(Lc.CameraAlt, stringResource(R.string.t_looked_at), host(args.str("url")))
        "web_search" -> Described(Lc.Language, stringResource(R.string.t_web), args.str("query"))
        "research" -> Described(Lc.TravelExplore, stringResource(R.string.t_research), args.str("question").ifBlank { args.str("query") })
        "fetch_url", "web_fetch", "read_url" -> Described(Lc.Language, stringResource(R.string.t_read), host(args.str("url")))
        "browser" -> Described(Lc.Language, stringResource(R.string.t_browser), host(args.str("url")).ifBlank { args.str("action") })
        "github" -> Described(Lc.Code, stringResource(R.string.t_github), args.str("action").ifBlank { args.str("repo") })
        "todo_write", "todos" -> Described(Lc.Checklist, stringResource(R.string.t_tasks), "")
        "ask_user" -> Described(Lc.HelpOutline, stringResource(R.string.t_asked), args.str("question"))
        "use_skill" -> Described(Lc.AutoAwesome, stringResource(R.string.t_skill), args.str("name"))
        "remember", "memory" -> Described(Lc.Psychology, stringResource(R.string.t_memory), "")
        "generate_image", "image" -> Described(Lc.Image, stringResource(R.string.t_image), args.str("prompt"))
        "make_video", "video", "motion" -> Described(Lc.Movie, stringResource(R.string.t_video), args.str("title").ifBlank { args.str("prompt") })
        "agent", "task", "subagent", "batch" -> Described(Lc.Groups, stringResource(R.string.t_helper), args.str("description").ifBlank { args.str("prompt") })
        "schedule" -> Described(Lc.Schedule, stringResource(R.string.t_scheduled), args.str("name"))
        else -> Described(Lc.Build, stringResource(R.string.t_used), name.replace('_', ' '))
    }
}
