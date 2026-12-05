package io.github.n0x1r.rooted;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Message;
import android.print.PrintAttributes;
import android.print.PrintManager;
import android.util.Base64;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.view.WindowManager;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.Toast;

import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.Set;
import java.util.Collections;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Offline Android shell. Every WebView page with a native bridge is same-origin. */
public final class MainActivity extends Activity {
    private static final int DARK = Color.rgb(16, 34, 27);
    private static final int LIGHT = Color.rgb(231, 240, 219);
    private static final int MUTED = Color.rgb(177, 195, 173);
    private static final int MAX_EXPORT_BYTES = 20 * 1024 * 1024;
    private static final int CREATE_DOCUMENT = 7001;
    private static final int MAX_PENDING_EXPORTS = 4;
    private static final Object PYTHON_LOCK = new Object();
    private static String backendUrl;

    private final ExecutorService io = Executors.newSingleThreadExecutor();
    private final ArrayDeque<PendingExport> exportQueue = new ArrayDeque<>();
    private volatile WebView webView;
    // A renderer can be shared by main and temporary target=_blank WebViews.
    // Every associated client must acknowledge renderer loss to keep the app alive.
    private final Set<WebView> popupViews = new HashSet<>();
    private volatile boolean rendererLost;
    private FrameLayout root;
    private LinearLayout loading;
    private TextView loadingMessage;
    private TextView loadingDetail;
    private ProgressBar progress;
    private Button retry;
    private PendingExport currentExport;
    private final Object exportBudgetLock = new Object();
    private long reservedExportBytes;
    private int reservedExportCount;
    private Uri trustedOrigin;
    private boolean starting;
    private boolean pageFailed;
    private volatile boolean destroyed;
    private String savedRoute;
    private Object modernBackCallback;

    @Override public void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
        if (Build.VERSION.SDK_INT >= 30) getWindow().setDecorFitsSystemWindows(false);
        getWindow().setStatusBarColor(DARK);
        getWindow().setNavigationBarColor(DARK);
        savedRoute = savedInstanceState == null
                ? getPreferences(MODE_PRIVATE).getString("last_route", "/dashboard")
                : savedInstanceState.getString("rooted_route", "/dashboard");
        createViews();
        configureWebView();
        if (Build.VERSION.SDK_INT >= 33) modernBackCallback = Api33Back.register(this, this::navigateBack);
        startWorkspace();
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private void createViews() {
        root = new FrameLayout(this);
        root.setBackgroundColor(DARK);
        root.setOnApplyWindowInsetsListener((view, insets) -> {
            if (Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets bars = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                android.graphics.Insets ime = insets.getInsets(WindowInsets.Type.ime());
                view.setPadding(bars.left, bars.top, bars.right, Math.max(bars.bottom, ime.bottom));
                return WindowInsets.CONSUMED;
            }
            view.setPadding(insets.getSystemWindowInsetLeft(), insets.getSystemWindowInsetTop(),
                    insets.getSystemWindowInsetRight(), insets.getSystemWindowInsetBottom());
            return insets.consumeSystemWindowInsets();
        });
        webView = new WebView(this);
        webView.setBackgroundColor(DARK);
        webView.setVisibility(View.INVISIBLE);
        root.addView(webView, new FrameLayout.LayoutParams(-1, -1));

        loading = new LinearLayout(this);
        loading.setOrientation(LinearLayout.VERTICAL);
        loading.setGravity(Gravity.CENTER);
        loading.setPadding(dp(28), dp(28), dp(28), dp(28));
        loading.setBackgroundColor(DARK);
        ImageView icon = new ImageView(this);
        icon.setImageResource(R.drawable.ic_rooted);
        icon.setContentDescription("Rooted");
        loading.addView(icon, new LinearLayout.LayoutParams(dp(80), dp(80)));
        TextView title = text("rooted.", 36, LIGHT);
        title.setTypeface(null, android.graphics.Typeface.BOLD);
        loading.addView(title);
        TextView subtitle = text(getString(R.string.launch_title), 22, LIGHT);
        LinearLayout.LayoutParams subtitleLayout = new LinearLayout.LayoutParams(-1, -2);
        subtitleLayout.topMargin = dp(18);
        loading.addView(subtitle, subtitleLayout);
        loadingMessage = text(getString(R.string.launch_message), 16, MUTED);
        LinearLayout.LayoutParams messageLayout = new LinearLayout.LayoutParams(-1, -2);
        messageLayout.topMargin = dp(15);
        loading.addView(loadingMessage, messageLayout);
        loadingDetail = text(getString(R.string.launch_detail), 14, MUTED);
        LinearLayout.LayoutParams detailLayout = new LinearLayout.LayoutParams(-1, -2);
        detailLayout.topMargin = dp(9);
        loading.addView(loadingDetail, detailLayout);
        progress = new ProgressBar(this);
        LinearLayout.LayoutParams progressLayout = new LinearLayout.LayoutParams(dp(32), dp(32));
        progressLayout.topMargin = dp(24);
        loading.addView(progress, progressLayout);
        retry = new Button(this);
        retry.setText(R.string.retry);
        retry.setVisibility(View.GONE);
        retry.setOnClickListener(view -> {
            if (rendererLost || webView == null) {
                // A crashed WebView must never be reused. The Python singleton
                // and app-private database survive Activity recreation.
                retry.setEnabled(false);
                recreate();
            } else if (trustedOrigin != null && backendUrl != null) {
                showLoading("Reopening your workspace…", getString(R.string.launch_detail));
                loadWorkspace();
            } else startWorkspace();
        });
        LinearLayout.LayoutParams retryLayout = new LinearLayout.LayoutParams(-2, -2);
        retryLayout.topMargin = dp(18);
        loading.addView(retry, retryLayout);
        root.addView(loading, new FrameLayout.LayoutParams(-1, -1));
        setContentView(root);
        root.requestApplyInsets();
    }

    private TextView text(String value, int size, int color) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextSize(size);
        view.setTextColor(color);
        view.setGravity(Gravity.CENTER);
        return view;
    }

    private void configureWebView() {
        WebView.setWebContentsDebuggingEnabled(BuildConfig.DEBUG);
        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setAllowFileAccessFromFileURLs(false);
        settings.setAllowUniversalAccessFromFileURLs(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setMediaPlaybackRequiresUserGesture(true);
        settings.setSupportMultipleWindows(true);
        settings.setJavaScriptCanOpenWindowsAutomatically(false);
        settings.setSafeBrowsingEnabled(true);
        CookieManager.getInstance().setAcceptCookie(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(webView, false);
        webView.addJavascriptInterface(new NativeBridge(), "RootedAndroid");
        webView.setWebViewClient(new LocalClient());
        webView.setWebChromeClient(new WebChromeClient() {
            @Override public boolean onCreateWindow(WebView view, boolean dialog, boolean userGesture, Message resultMessage) {
                if (!isCurrentView(view) || !userGesture
                        || !(resultMessage.obj instanceof WebView.WebViewTransport)) return false;
                // The temporary target never receives the application bridge or JS access.
                WebView popup = new WebView(MainActivity.this);
                popupViews.add(popup);
                popup.getSettings().setJavaScriptEnabled(false);
                popup.getSettings().setAllowFileAccess(false);
                popup.getSettings().setAllowContentAccess(false);
                popup.setWebViewClient(new PopupClient(popup));
                ((WebView.WebViewTransport) resultMessage.obj).setWebView(popup);
                resultMessage.sendToTarget();
                return true;
            }
            @Override public void onCloseWindow(WebView window) {
                discardPopup(window);
            }
        });
        webView.setDownloadListener((url, agent, disposition, mime, length) -> {
            if (!trustedPage()) return;
            Uri uri = Uri.parse(url);
            if (!isLocal(uri)) {
                toast("Use the app's export button to save this file.");
                return;
            }
            // Android's HttpURLConnection does not share WebView cookies automatically.
            String cookie = CookieManager.getInstance().getCookie(url);
            String name = uri.getPath() != null && uri.getPath().contains("practice-pack")
                    ? "rooted-linux-practice.zip" : "rooted-progress.json";
            long reservation = length < 0 ? MAX_EXPORT_BYTES : length;
            if (!reserveExport(reservation)) {
                toast("Finish the pending export before saving another large file.");
                return;
            }
            io.execute(() -> downloadLocal(url, cookie, name, mime, reservation));
        });
    }

    private void startWorkspace() {
        if (starting || destroyed || rendererLost || webView == null) return;
        starting = true;
        showLoading(getString(R.string.launch_message), getString(R.string.launch_detail));
        Context application = getApplicationContext();
        String filesDirectory = getFilesDir().getAbsolutePath();
        io.execute(() -> {
            try {
                String url;
                synchronized (PYTHON_LOCK) {
                    if (!Python.isStarted()) Python.start(new AndroidPlatform(application));
                    if (backendUrl == null) {
                        backendUrl = Python.getInstance().getModule("rooted.android_bridge")
                                .callAttr("start", filesDirectory).toString();
                    }
                    url = backendUrl;
                }
                Uri parsed = Uri.parse(url);
                if (!"http".equals(parsed.getScheme()) || !"127.0.0.1".equals(parsed.getHost())
                        || parsed.getPort() < 1 || parsed.getPort() > 65535 || parsed.getUserInfo() != null) {
                    throw new IllegalStateException("The workspace did not return a loopback URL.");
                }
                runOnUiThread(() -> {
                    starting = false;
                    if (destroyed || rendererLost || webView == null) return;
                    trustedOrigin = parsed.buildUpon().path("").query(null).fragment(null).build();
                    loadWorkspace();
                });
            } catch (Exception error) {
                if (BuildConfig.DEBUG) {
                    // PyException includes its Python cause in the message. Never
                    // log a raw Throwable: a failed bootstrap could contain a token.
                    String detail = String.valueOf(error).replaceAll(
                            "(?i)(android_session|RootedAndroidSession)=[^\\s;&\"']+", "$1=[redacted]");
                    Log.e("RootedStartup", detail);
                }
                synchronized (PYTHON_LOCK) { backendUrl = null; }
                runOnUiThread(() -> {
                    starting = false;
                    if (!destroyed && !rendererLost) showError("Your local workspace could not start.",
                            "Try again. If this continues, close Rooted and reopen it. Your saved learning data stays on this device.");
                });
            }
        });
    }

    private void loadWorkspace() {
        if (destroyed || rendererLost || webView == null || backendUrl == null) return;
        pageFailed = false;
        Uri.Builder builder = Uri.parse(backendUrl).buildUpon();
        if (savedRoute != null && savedRoute.startsWith("/") && savedRoute.length() <= 2048) {
            builder.encodedFragment(savedRoute);
        }
        webView.loadUrl(builder.build().toString());
    }

    private boolean isLocal(Uri uri) {
        Uri origin = trustedOrigin;
        return uri != null && origin != null && "http".equals(uri.getScheme())
                && "127.0.0.1".equals(uri.getHost()) && uri.getPort() == origin.getPort()
                && uri.getUserInfo() == null;
    }

    private boolean isCurrentView(WebView view) {
        return !destroyed && !rendererLost && view != null && view == webView;
    }

    private boolean trustedPage() {
        WebView current = webView;
        if (!isCurrentView(current)) return false;
        String url = current.getUrl();
        return url != null && isLocal(Uri.parse(url));
    }

    private static void detachAndDestroy(WebView view) {
        // Only View-parent bookkeeping and destroy() are permitted after a
        // renderer exits. Do not query the dead page or call stopLoading().
        if (view.getParent() instanceof ViewGroup) ((ViewGroup) view.getParent()).removeView(view);
        view.destroy();
    }

    private void discardPopup(WebView popup) {
        if (popupViews.remove(popup)) detachAndDestroy(popup);
    }

    private void mainRendererGone(WebView failed) {
        if (failed != webView) return;
        rendererLost = true;
        pageFailed = true;
        // The latest SPA hash was saved during history updates. Do not read a
        // URL from this dead view: the Python backend and SQLite remain alive.
        webView = null;
        detachAndDestroy(failed);
        for (WebView popup : new ArrayList<>(popupViews)) discardPopup(popup);
        if (!destroyed) showError("Your learning view closed unexpectedly.",
                "Your saved progress and notes stay on this device. Try again to reopen your workspace.");
    }

    private final class PopupClient extends WebViewClient {
        private final WebView popup;
        private boolean closing;
        PopupClient(WebView popup) { this.popup = popup; }
        private boolean route(Uri uri) {
            if (closing || destroyed || rendererLost || !popupViews.contains(popup)) return true;
            closing = true;
            if (isLocal(uri)) {
                WebView current = webView;
                if (isCurrentView(current)) current.loadUrl(uri.toString());
            } else openExternal(uri);
            // Returning true already cancels this navigation. Post through the
            // live native container rather than invoking another dead-view API.
            root.post(() -> discardPopup(popup));
            return true;
        }
        @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
            return route(request.getUrl());
        }
        @Override public boolean shouldOverrideUrlLoading(WebView view, String url) {
            return route(Uri.parse(url));
        }
        @Override public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
            return blockedResponse();
        }
        @Override public boolean onRenderProcessGone(WebView view, RenderProcessGoneDetail detail) {
            closing = true;
            discardPopup(view);
            if (!destroyed && !rendererLost) toast("That link could not open. Please try again.");
            return true;
        }
    }

    private static WebResourceResponse blockedResponse() {
        return new WebResourceResponse("text/plain", "UTF-8", 403, "Blocked", Collections.emptyMap(),
                new ByteArrayInputStream("This view only loads the local Rooted workspace.".getBytes(java.nio.charset.StandardCharsets.UTF_8)));
    }

    private final class LocalClient extends WebViewClient {
        @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
            if (!isCurrentView(view)) return true;
            if (isLocal(request.getUrl())) return false;
            if (request.isForMainFrame() && request.hasGesture()) openExternal(request.getUrl());
            return true;
        }
        @Override public boolean shouldOverrideUrlLoading(WebView view, String url) {
            if (!isCurrentView(view)) return true;
            Uri uri = Uri.parse(url);
            if (isLocal(uri)) return false;
            openExternal(uri);
            return true;
        }
        @Override public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
            return isCurrentView(view) && isLocal(request.getUrl()) ? null : blockedResponse();
        }
        @Override public void onPageStarted(WebView view, String url, android.graphics.Bitmap icon) {
            if (isCurrentView(view) && !isLocal(Uri.parse(url))) view.stopLoading();
        }
        @Override public void onPageFinished(WebView view, String url) {
            if (!isCurrentView(view) || pageFailed || !isLocal(Uri.parse(url))) return;
            saveRoute();
            webView.setVisibility(View.VISIBLE);
            loading.setVisibility(View.GONE);
            CookieManager.getInstance().flush();
        }
        @Override public void doUpdateVisitedHistory(WebView view, String url, boolean reload) {
            if (isCurrentView(view) && isLocal(Uri.parse(url))) saveRoute();
        }
        @Override public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
            if (isCurrentView(view) && request.isForMainFrame()) {
                pageFailed = true;
                showError("Your workspace is temporarily unavailable.", "Try reopening it. Your saved lessons and notes remain on this device.");
            }
        }
        @Override public boolean onRenderProcessGone(WebView view, RenderProcessGoneDetail detail) {
            mainRendererGone(view);
            return true;
        }
    }

    private void openExternal(Uri uri) {
        if (uri == null || !"https".equals(uri.getScheme()) || uri.getHost() == null || uri.getUserInfo() != null) {
            toast("This link cannot open inside Rooted.");
            return;
        }
        try {
            Intent intent = new Intent(Intent.ACTION_VIEW, uri);
            intent.addCategory(Intent.CATEGORY_BROWSABLE);
            startActivity(intent);
        } catch (ActivityNotFoundException error) {
            toast("Install or enable a browser to open this learning resource.");
        }
    }

    private void showLoading(String message, String detail) {
        pageFailed = false;
        loadingMessage.setText(message);
        loadingDetail.setText(detail);
        progress.setVisibility(View.VISIBLE);
        retry.setVisibility(View.GONE);
        retry.setEnabled(true);
        loading.setVisibility(View.VISIBLE);
    }

    private void showError(String message, String detail) {
        loadingMessage.setText(message);
        loadingDetail.setText(detail);
        progress.setVisibility(View.GONE);
        retry.setVisibility(View.VISIBLE);
        retry.setEnabled(true);
        loading.setVisibility(View.VISIBLE);
    }

    private void saveRoute() {
        if (!trustedPage()) return;
        String route = Uri.parse(webView.getUrl()).getEncodedFragment();
        if (route == null || !route.startsWith("/") || route.length() > 2048) return;
        savedRoute = route;
        // Never persist the port, bootstrap query, session key or entire URL.
        getPreferences(MODE_PRIVATE).edit().putString("last_route", route).apply();
    }

    private void toast(String message) {
        if (!destroyed) Toast.makeText(this, message, Toast.LENGTH_SHORT).show();
    }

    public final class NativeBridge {
        @JavascriptInterface public void copyText(String value) {
            if (value == null || value.length() > 200000) return;
            runOnUiThread(() -> {
                if (!trustedPage()) return;
                ClipboardManager manager = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
                if (manager != null) {
                    manager.setPrimaryClip(ClipData.newPlainText("Rooted", value));
                    toast("Copied to clipboard");
                }
            });
        }

        @JavascriptInterface public void saveFile(String filename, String mime, String encoded) {
            if (filename != null && filename.length() > 512 || mime != null && mime.length() > 128) {
                runOnUiThread(() -> toast("This export has an invalid filename or type."));
                return;
            }
            if (encoded == null || encoded.length() > 4L * ((MAX_EXPORT_BYTES + 2L) / 3L)) {
                runOnUiThread(() -> toast("This export exceeds the 20 MB limit."));
                return;
            }
            int padding = encoded.endsWith("==") ? 2 : encoded.endsWith("=") ? 1 : 0;
            long reservation = Math.max(0, encoded.length() * 3L / 4L - padding);
            // Reserve before posting/decode so queued Base64 inputs cannot bypass
            // the combined 20 MiB / four-export bound.
            if (!reserveExport(reservation)) {
                runOnUiThread(() -> toast("Finish the pending export before saving another large file."));
                return;
            }
            runOnUiThread(() -> {
                if (!trustedPage()) { releaseExport(reservation); return; }
                io.execute(() -> {
                    try {
                        byte[] bytes = Base64.decode(encoded, Base64.DEFAULT);
                        if (bytes.length > reservation) throw new IOException("Export too large");
                        runOnUiThread(() -> {
                            if (trustedPage()) enqueueExport(filename, mime, bytes, reservation);
                            else releaseExport(reservation);
                        });
                    } catch (IllegalArgumentException | IOException error) {
                        releaseExport(reservation);
                        runOnUiThread(() -> toast("This export could not be prepared. Please try again."));
                    }
                });
            });
        }

        @JavascriptInterface public void printPage() {
            runOnUiThread(() -> {
                if (!trustedPage()) return;
                PrintManager manager = (PrintManager) getSystemService(Context.PRINT_SERVICE);
                if (manager == null) { toast("Printing is not available on this device."); return; }
                try {
                    manager.print("Rooted learning", webView.createPrintDocumentAdapter("Rooted learning"),
                            new PrintAttributes.Builder().build());
                } catch (RuntimeException error) {
                    toast("The print dialog could not open. Try again from this page.");
                }
            });
        }
    }

    private void downloadLocal(String url, String cookie, String filename, String mime, long reservation) {
        HttpURLConnection connection = null;
        try {
            if (!isLocal(Uri.parse(url))) throw new IOException("Untrusted download");
            connection = (HttpURLConnection) new URL(url).openConnection();
            connection.setConnectTimeout(10000);
            connection.setReadTimeout(30000);
            connection.setInstanceFollowRedirects(false);
            if (cookie != null) connection.setRequestProperty("Cookie", cookie);
            int response = connection.getResponseCode();
            if (response != 200 || connection.getContentLengthLong() > reservation) throw new IOException("Download unavailable");
            byte[] bytes;
            try (InputStream input = connection.getInputStream(); ByteArrayOutputStream output = new ByteArrayOutputStream()) {
                byte[] buffer = new byte[32768];
                int count;
                while ((count = input.read(buffer)) != -1) {
                    if (output.size() + count > reservation) throw new IOException("Export too large");
                    output.write(buffer, 0, count);
                }
                bytes = output.toByteArray();
            }
            // A provider/connection can fail while closing. Queue success only
            // after every resource closes, so this reservation is released once.
            runOnUiThread(() -> {
                if (trustedPage()) enqueueExport(filename, mime, bytes, reservation);
                else releaseExport(reservation);
            });
        } catch (IOException error) {
            releaseExport(reservation);
            runOnUiThread(() -> toast("This file could not be downloaded. Please try again."));
        } finally {
            if (connection != null) connection.disconnect();
        }
    }

    private static String safeName(String filename) {
        String name = filename == null ? "rooted-export" : filename.replaceAll("[\\\\/\\p{Cntrl}:*?\"<>|]", "_").trim();
        while (name.startsWith(".")) name = name.substring(1);
        if (name.isEmpty()) name = "rooted-export";
        return name.substring(0, Math.min(name.length(), 120));
    }

    private static String safeMime(String mime) {
        String value = mime == null ? "" : mime.toLowerCase(Locale.ROOT).trim();
        return value.matches("[a-z0-9][a-z0-9!#$&^_.+\\-]*/[a-z0-9][a-z0-9!#$&^_.+\\-]*") ? value : "application/octet-stream";
    }

    private static final class PendingExport {
        final String filename;
        final String mime;
        final byte[] bytes;
        final long reservation;
        PendingExport(String filename, String mime, byte[] bytes, long reservation) {
            this.filename = safeName(filename);
            this.mime = safeMime(mime);
            this.bytes = bytes;
            this.reservation = reservation;
        }
    }

    private boolean reserveExport(long bytes) {
        synchronized (exportBudgetLock) {
            if (bytes < 0 || bytes > MAX_EXPORT_BYTES || reservedExportCount >= MAX_PENDING_EXPORTS
                    || reservedExportBytes + bytes > MAX_EXPORT_BYTES) return false;
            reservedExportBytes += bytes;
            reservedExportCount += 1;
            return true;
        }
    }

    private void releaseExport(long bytes) {
        synchronized (exportBudgetLock) {
            reservedExportBytes -= bytes;
            reservedExportCount -= 1;
        }
    }

    private void enqueueExport(String filename, String mime, byte[] bytes, long reservation) {
        if (destroyed) { releaseExport(reservation); return; }
        exportQueue.addLast(new PendingExport(filename, mime, bytes, reservation));
        launchNextExport();
    }

    private void launchNextExport() {
        if (destroyed || currentExport != null || exportQueue.isEmpty()) return;
        currentExport = exportQueue.removeFirst();
        Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType(currentExport.mime);
        intent.putExtra(Intent.EXTRA_TITLE, currentExport.filename);
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
        try {
            startActivityForResult(intent, CREATE_DOCUMENT);
        } catch (ActivityNotFoundException error) {
            toast("A document picker is required to save exports on this device.");
            finishExport();
        }
    }

    private void finishExport() {
        if (currentExport != null) releaseExport(currentExport.reservation);
        currentExport = null;
        launchNextExport();
    }

    @Override protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode != CREATE_DOCUMENT) return;
        if (currentExport == null) {
            toast("Please export that file again from Rooted.");
            return;
        }
        if (resultCode != RESULT_OK || data == null || data.getData() == null) {
            toast("Export cancelled. Your work is still saved in Rooted.");
            finishExport();
            return;
        }
        Uri destination = data.getData();
        if (!"content".equals(destination.getScheme())) {
            toast("Choose a destination in the document picker.");
            finishExport();
            return;
        }
        PendingExport export = currentExport;
        io.execute(() -> {
            boolean saved = false;
            try (OutputStream output = getContentResolver().openOutputStream(destination, "w")) {
                if (output == null) throw new IOException("No output stream");
                output.write(export.bytes);
                output.flush();
                saved = true;
            } catch (IOException | SecurityException error) {
                // Closing a provider stream may commit the write and can itself
                // fail. Never report success after a close/commit error.
                saved = false;
            }
            final boolean success = saved;
            runOnUiThread(() -> {
                if (destroyed) return;
                toast(success ? "Saved " + export.filename : "The file was not saved. Check the destination and try again.");
                finishExport();
            });
        });
    }

    @Override protected void onSaveInstanceState(Bundle outState) {
        saveRoute();
        outState.putString("rooted_route", savedRoute);
        // WebView state contains a process-specific URL; do not restore it.
        super.onSaveInstanceState(outState);
    }

    @Override protected void onResume() {
        super.onResume();
        if (isCurrentView(webView)) {
            webView.onResume();
            if (trustedPage()) webView.evaluateJavascript("window.dispatchEvent(new Event('rooted:resume'));", null);
        }
    }

    @Override protected void onPause() {
        saveRoute();
        if (isCurrentView(webView)) {
            if (trustedPage()) webView.evaluateJavascript("window.dispatchEvent(new Event('rooted:background'));", null);
            webView.onPause();
        }
        CookieManager.getInstance().flush();
        super.onPause();
    }

    private void navigateBack() {
        if (trustedPage() && webView.canGoBack()) webView.goBack();
        else finish();
    }

    @Override public void onBackPressed() {
        navigateBack();
    }

    /** Isolate newer platform types so Android 8–12 never need to load them. */
    @android.annotation.TargetApi(33)
    private static final class Api33Back {
        static Object register(Activity activity, Runnable action) {
            android.window.OnBackInvokedCallback callback = action::run;
            activity.getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                    android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, callback);
            return callback;
        }
        static void unregister(Activity activity, Object callback) {
            activity.getOnBackInvokedDispatcher().unregisterOnBackInvokedCallback(
                    (android.window.OnBackInvokedCallback) callback);
        }
    }

    @Override protected void onDestroy() {
        destroyed = true;
        if (Build.VERSION.SDK_INT >= 33 && modernBackCallback != null) Api33Back.unregister(this, modernBackCallback);
        for (PendingExport pending : exportQueue) releaseExport(pending.reservation);
        exportQueue.clear();
        if (currentExport != null) releaseExport(currentExport.reservation);
        currentExport = null;
        for (WebView popup : new ArrayList<>(popupViews)) discardPopup(popup);
        WebView current = webView;
        webView = null;
        if (current != null) {
            current.removeJavascriptInterface("RootedAndroid");
            current.stopLoading();
            detachAndDestroy(current);
        }
        io.shutdown();
        super.onDestroy();
    }
}
