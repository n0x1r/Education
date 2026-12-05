# Rooted for Android

An installable Android edition of the Rooted Linux learning app. It embeds **Python 3.12 with Chaquopy** and runs the same course, review scheduler, workbenches, virtual labs and SQLite storage used by the desktop version. The interface is served privately on `127.0.0.1` and displayed in an Android WebView.

The installed app does not require Termux, a separate Python installation, an external server or an account. Course content and built-in practice work offline. Links to third-party real Linux environments open in your browser and require the connectivity/access specified by those providers.

## Device requirements

- Android **8.0 / API 26** or newer.
- A supported 64-bit device: **arm64-v8a** or **x86_64**.
- An enabled, up-to-date Android System WebView or equivalent WebView provider.

A 32-bit-only Android device is not supported by this Python 3.12 build. The application ID is `io.github.n0x1r.rooted`; the debug build uses `io.github.n0x1r.rooted.debug` so it can coexist with the release app.

## Install and use

[Download the signed Rooted 1.3.0 APK](https://github.com/n0x1r/Education/releases/tag/android-v1.3.0), then open it on your Android device. Android may ask you to allow app installation from the source you used to open that APK. Launch **Rooted** from your app launcher. First launch extracts the bundled Python package before opening your workspace; later launches reuse the installation and saved learning data.

Learning progress and notes live in this application's private files. They remain across restarts and app updates signed with the same key. Uninstalling Rooted or clearing its data removes them. Use the app's export controls before removing the installation.

- Android Back navigates the in-app page history before leaving the activity.
- Rotation preserves the active WebView. Across process death, Rooted restores only the last course route; the local server port/session are recreated securely.
- Progress/practice downloads use Android's **Create document** picker. Choose a local destination for an offline copy. Saving and cancellation are reported separately.
- Clipboard and print actions use Android's native services. Printing can offer **Save as PDF**, depending on your device's print service.
- The app requests no shared-storage permission. Export access is granted by the destination you explicitly select.

## Build

The repository's `linux/rooted/` directory is the application source of truth. Do not create a second copy here. Gradle copies only that package into generated Python sources, excludes caches/bytecode/databases, and bundles its static files and reference data. The Python bridge must provide:

```python
# linux/rooted/android_bridge.py
start(files_directory: str) -> str
```

`start` returns a ready loopback URL such as `http://127.0.0.1:PORT/?android_session=...`. The bootstrap is invoked off the UI thread and is expected to be process-idempotent. Python's timezone data is supplied by the pinned `tzdata==2025.2` wheel.

Build versions:

| Component | Version |
| --- | --- |
| Gradle | 8.11.1 |
| Android Gradle Plugin | 8.9.1 |
| Chaquopy | 17.2.0 |
| Embedded Python | 3.12 |
| Compile / target SDK | 35 |
| Minimum SDK | 26 |
| Java bytecode | 17 |
| App version | 1.3.0 / 10300 |

Use JDK 17 or a compatible newer build JDK such as JDK 21. Install Android SDK platform 35 and its build tools, then configure `ANDROID_HOME` or an untracked `local.properties` file. The build host needs Python 3.12 for the Chaquopy build process; set `ROOTED_BUILD_PYTHON` to its absolute executable path when it is not on the normal path.

From `android/`:

```bash
./gradlew :app:assembleDebug
```

The first build needs internet access for Gradle, Android plugins, Python and the pinned timezone wheel. Once installed, the app's local learning features do not need the network.

The debug APK is written under `app/build/outputs/apk/debug/`. Debug builds enable WebView debugging and have a separate app-data namespace. Release builds disable WebView debugging.

For a signed release, provide the following through your shell's environment or a CI secret manager; do not commit their values or the keystore:

```text
ROOTED_ANDROID_KEYSTORE       Absolute path to an existing keystore outside the repository
ROOTED_ANDROID_STORE_PASSWORD Keystore password
ROOTED_ANDROID_KEY_ALIAS      Signing alias
ROOTED_ANDROID_KEY_PASSWORD   Signing-key password
```

Then run:

```bash
./gradlew :app:assembleRelease
```

Without `ROOTED_ANDROID_KEYSTORE`, Gradle creates an unsigned release artifact. Use a signed artifact for installation and retain the same signing key for future updates. Keystores, SDK paths, APKs and local build outputs are ignored by Git.

## Native boundary

The activity grants JavaScript access to `RootedAndroid` only in its controlled WebView. The WebView:

- Loads only the exact `http://127.0.0.1:PORT` origin returned by the embedded backend.
- Blocks other main-frame and subresource origins, file/content access, universal file access and mixed content.
- Opens user-selected external **HTTPS** links in another app. Temporary `_blank` targets have no JavaScript bridge and never load an external page with it.
- Uses an Android network-security policy that permits cleartext only for `127.0.0.1`.
- Persists no full bootstrap URL, port, session token or request logs in preferences. Only the SPA fragment is restored.

Bridge methods used by the web interface:

```javascript
RootedAndroid.saveFile(filename, mimeType, base64Bytes); // async Android document picker
RootedAndroid.copyText(text);                          // Android clipboard
RootedAndroid.printPage();                             // native print dialog
```

Exports are serialized through one document picker at a time and bounded to four pending requests and 20 MiB of queued payload bytes, reserved before Base64 decoding. Filenames and MIME types are normalized before the picker opens. A same-origin DownloadListener provides a fallback for direct download links and forwards the WebView session cookie only to the trusted loopback origin. No export data is automatically uploaded.

The shell dispatches `rooted:background` and `rooted:resume` window events for the web client to flush pending notes or refresh its saved state. A WebView reload never restores a stale server URL from a previous process.

The bundled terminal remains a Python simulation. Installing the Android app does not grant a real Linux shell, device-root access or arbitrary code execution. Use its practice-pack export or external lab links when a lesson calls for real Linux tools.

## GitHub downloads and repeatable builds

Prebuilt user APKs are published on the repository's [Releases page](https://github.com/n0x1r/Education/releases). Download an asset ending in `.apk`, not GitHub's automatic source ZIP. Check the release's SHA-256 file if you want to verify your download. There is no Google Play listing in this project.

The Android workflow builds a separate, installable **debug** app on source changes. The debug app is a development artifact, enables WebView debugging, and does not share data with the normal release app. Its CI-generated certificate is not a stable release-update identity. Use release APKs signed with the retained Rooted key for normal upgrades.

The workflow also builds a signed release when the repository owner configures these Actions secrets:

```text
ROOTED_ANDROID_KEYSTORE_B64   Base64 contents of the retained release keystore
ROOTED_ANDROID_STORE_PASSWORD
ROOTED_ANDROID_KEY_ALIAS
ROOTED_ANDROID_KEY_PASSWORD
```

Keep the key and passwords in a private backup; never commit or attach them to a public release. The current GitHub connection cannot create repository secrets, so owner configuration is needed for future automatic signed builds. The initial signed APK is built separately with the retained key.

This Android release includes the offline course coach and does not expose generative Ollama configuration as an app setting. The desktop environment-variable setup does not configure an installed APK, and the app does not connect to a model on another computer. The offline course coach requires no separate service. Android progress is stored on the phone and is separate from desktop progress. JSON export supports reviewing/backing up your work; this version does not import that JSON or provide cross-device sync.
