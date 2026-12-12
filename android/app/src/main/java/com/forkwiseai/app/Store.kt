package com.forkwiseai.app

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.net.Uri

/**
 * Myket's own links: they open the Myket app on the right page. Without Myket installed,
 * the same page opens on myket.ir in the browser.
 */
object Store {
    private fun open(context: Context, app: String, web: String) {
        val intent = Intent(Intent.ACTION_VIEW, Uri.parse(app)).setPackage(Languages.MYKET).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        try {
            context.startActivity(intent)
        } catch (problem: ActivityNotFoundException) {
            runCatching { context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(web)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }
        }
    }

    /** The comment and rating page for this app. */
    fun rate(context: Context) = open(context, "myket://comment?id=" + context.packageName, "https://myket.ir/app/" + context.packageName)

    /** This app's page, where a newer version shows an update button. */
    fun page(context: Context) = open(context, "myket://details?id=" + context.packageName, "https://myket.ir/app/" + context.packageName)

    /** Every app from the same developer. */
    fun developer(context: Context) = open(context, "myket://developer/" + context.packageName, "https://myket.ir/app/" + context.packageName)

    fun hasMyket(context: Context): Boolean = runCatching { context.packageManager.getPackageInfo(Languages.MYKET, 0); true }.getOrDefault(false)
}
