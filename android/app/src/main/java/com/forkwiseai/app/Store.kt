package com.forkwiseai.app

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.net.Uri

/**
 * The app store the app came from: Myket or Cafe Bazaar. Rating, updates and "more apps" open in
 * that store's own app with its own links; without it, the store's web page opens instead.
 * An app installed from a file uses whichever of the two stores is on the phone, Myket first.
 */
enum class Store(val pkg: String, val label: Int) {
    Myket("ir.mservices.market", R.string.store_myket),
    Bazaar("com.farsitel.bazaar", R.string.store_bazaar);

    fun rate(context: Context) = when (this) {
        Myket -> open(context, Intent.ACTION_VIEW, "myket://comment?id=" + context.packageName, web(context))
        Bazaar -> open(context, Intent.ACTION_EDIT, "bazaar://details?id=" + context.packageName, web(context))
    }

    fun page(context: Context) = when (this) {
        Myket -> open(context, Intent.ACTION_VIEW, "myket://details?id=" + context.packageName, web(context))
        Bazaar -> open(context, Intent.ACTION_VIEW, "bazaar://details?id=" + context.packageName, web(context))
    }

    fun developer(context: Context) = when (this) {
        Myket -> open(context, Intent.ACTION_VIEW, "myket://developer/" + context.packageName, web(context))
        // Bazaar lists a developer's apps by developer id, which only exists once the app is published there.
        Bazaar -> page(context)
    }

    private fun web(context: Context) = when (this) {
        Myket -> "https://myket.ir/app/" + context.packageName
        Bazaar -> "https://cafebazaar.ir/app/" + context.packageName
    }

    private fun open(context: Context, action: String, link: String, fallback: String) {
        val intent = Intent(action, Uri.parse(link)).setPackage(pkg).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        try {
            context.startActivity(intent)
        } catch (problem: ActivityNotFoundException) {
            runCatching { context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(fallback)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }
        }
    }

    companion object {
        fun installed(context: Context, store: Store): Boolean =
            runCatching { context.packageManager.getPackageInfo(store.pkg, 0); true }.getOrDefault(false)

        /** The store this build is for: the Myket build only knows Myket, the Bazaar build only Bazaar, the website build none. */
        fun current(@Suppress("UNUSED_PARAMETER") context: Context): Store? = when (BuildConfig.STORE) {
            "myket" -> Myket
            "bazaar" -> Bazaar
            else -> null
        }

        /** True when this build has a store and that store's app is on the phone, so asking for a rating makes sense. */
        fun available(context: Context): Boolean = current(context)?.let { installed(context, it) } ?: false

        fun rate(context: Context) { current(context)?.rate(context) }

        /** Updates come from the store the app came from; the website build looks on the download page. */
        fun page(context: Context) {
            val store = current(context)
            if (store != null) store.page(context)
            else runCatching { context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(BuildConfig.SITE_URL + "/download")).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }
        }

        fun developer(context: Context) { current(context)?.developer(context) }
    }
}
