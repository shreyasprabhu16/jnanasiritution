# Future Native Android Wrapper — `FLAG_SECURE` Screenshot Blocking

Because standard web browsers cannot block OS-level screenshots or screen recordings, JNANASIRI recommends a dedicated Android wrapper app (Kotlin / Android WebView or Flutter/Capacitor) if strict hardware-enforced screenshot blocking is required.

## Kotlin Example (`MainActivity.kt`)

```kotlin
import android.os.Bundle
import android.view.WindowManager
import androidx.appcompat.app.AppCompatActivity

class MainActivity : AppCompatActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        // Blocks screenshots, screen recordings, and app-switcher previews on Android
        window.setFlags(
            WindowManager.LayoutParams.FLAG_SECURE,
            WindowManager.LayoutParams.FLAG_SECURE
        )

        setContentView(R.layout.activity_main)
        // Load https://your-jnanasiri-domain.com inside a hardened WebView
    }
}
```

## Notes
- Pair `FLAG_SECURE` with the existing backend RBAC, short-lived `HttpOnly` sessions, hidden Google Drive streaming proxy, and dynamic student watermarking.
- Keep `allowFileAccess = false` and restrict WebView navigation to the JNANASIRI HTTPS origin only.
