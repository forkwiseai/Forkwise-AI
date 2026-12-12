package com.forkwiseai.app

import android.app.Application
import coil.ImageLoader
import coil.ImageLoaderFactory
import com.forkwiseai.app.data.Api
import com.forkwiseai.app.data.Prefs

class ForkwiseApp : Application(), ImageLoaderFactory {
    override fun onCreate() {
        super.onCreate()
        Prefs.init(this)
        Api.init(this)
        Prefs.launches = Prefs.launches + 1
        Languages.applyFirstRunDefault(this)
    }

    /** Pictures from the workspace need the session cookie: they load through the same client as the API. */
    override fun newImageLoader(): ImageLoader = ImageLoader.Builder(this).okHttpClient { Api.http }.crossfade(true).build()
}
