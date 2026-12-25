package dev.dioxus.main

import android.graphics.Color
import android.os.Bundle
import android.view.View
import android.webkit.WebView
import androidx.activity.OnBackPressedCallback
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat

typealias BuildConfig = vn.ces.studio.BuildConfig

/** Cửa sổ của app. Phần còn lại viết bằng Rust. */
class MainActivity : WryActivity() {
    private var web: WebView? = null
    override val handleBackNavigation = false

    override fun onWebViewCreate(webView: WebView) {
        web = webView
        webView.overScrollMode = View.OVER_SCROLL_NEVER
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // chừa thanh trạng thái, tai thỏ, thanh điều hướng, bàn phím: từ Android 15 app nào cũng tràn ra mép màn hình
        WindowCompat.setDecorFitsSystemWindows(window, false)
        window.decorView.setBackgroundColor(Color.rgb(26, 26, 27))
        WindowCompat.getInsetsController(window, window.decorView).run { isAppearanceLightStatusBars = false; isAppearanceLightNavigationBars = false }
        ViewCompat.setOnApplyWindowInsetsListener(findViewById(android.R.id.content)) { v, all ->
            val i = all.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout() or WindowInsetsCompat.Type.ime())
            v.setPadding(i.left, i.top, i.right, i.bottom)
            WindowInsetsCompat.CONSUMED
        }
        // nút lùi: đóng tấm trượt, về màn hình trước; đang ở lưới ảnh thì ra màn hình chính của máy, app vẫn nằm sẵn
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                val w = web ?: return moveOut()
                w.evaluateJavascript("cesBack()") { if (it != "true") moveOut() }
            }
        })
    }

    private fun moveOut() {
        moveTaskToBack(true)
    }
}
