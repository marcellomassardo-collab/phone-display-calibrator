/*
 * Camera handling adapted from Camera2RawFragment.java, Copyright 2015 The Android Open Source Project,
 * Apache License 2.0 (see LICENSE-Camera2Raw). Changes: fully manual captures, RAW only, frames summed and
 * sent to the computer over the USB cable. Pictures are never written to storage.
 */
package pdc.camera;

import android.app.Activity;
import android.content.pm.PackageManager;
import android.graphics.*;
import android.hardware.camera2.*;
import android.hardware.camera2.params.BlackLevelPattern;
import android.media.*;
import android.net.*;
import android.os.*;
import android.util.*;
import android.view.*;
import android.widget.*;
import java.io.*;
import java.nio.*;
import java.util.*;
import java.util.concurrent.*;

public class MainActivity extends Activity implements TextureView.SurfaceTextureListener {
    static final int PROTOCOL = 1;
    private TextureView view; private TextView text;
    private HandlerThread thread; private Handler handler;
    private CameraDevice camera; private CameraCaptureSession session; private ImageReader raw; private Surface preview;
    private CameraCharacteristics info; private Size size;
    private volatile float focusNow = 0, focusLocked = -1; private volatile boolean active, ready;
    private LocalServerSocket server; private int discard = 0;

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        FrameLayout f = new FrameLayout(this); view = new TextureView(this); text = new TextView(this);
        text.setTextSize(22); text.setTextColor(0xFFFFFFFF); text.setBackgroundColor(0xB0000000); text.setPadding(40, 24, 40, 24);
        f.addView(view); f.addView(text, new FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM)); setContentView(f);
        view.setSurfaceTextureListener(this); welcome();
        new Thread(this::serve, "computer").start();
    }
    private void welcome() { say(getString(R.string.start)); }

    @Override protected void onResume() {
        super.onResume(); active = true;
        thread = new HandlerThread("camera"); thread.start(); handler = new Handler(thread.getLooper());
        if (checkSelfPermission(android.Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
            if (shouldShowRequestPermissionRationale(android.Manifest.permission.CAMERA)) say(getString(R.string.permission));
            requestPermissions(new String[]{android.Manifest.permission.CAMERA}, 1);
        } else if (view.isAvailable()) open();
    }
    @Override protected void onPause() {
        active = false; ready = false; focusLocked = -1;
        if (session != null) { session.close(); session = null; }
        if (camera != null) { camera.close(); camera = null; }
        if (raw != null) { raw.close(); raw = null; }
        thread.quitSafely(); super.onPause();
    }
    @Override protected void onDestroy() { try { server.close(); } catch (Exception e) { } super.onDestroy(); }
    public void onSurfaceTextureAvailable(SurfaceTexture t, int w, int h) { if (active && checkSelfPermission(android.Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) open(); }
    public void onSurfaceTextureSizeChanged(SurfaceTexture t, int w, int h) { turn(); }
    public boolean onSurfaceTextureDestroyed(SurfaceTexture t) { return true; }
    public void onSurfaceTextureUpdated(SurfaceTexture t) { }
    void say(String s) { runOnUiThread(() -> text.setText(s)); }
    void trouble(Object e) { say(getString(R.string.camera, String.valueOf(e))); }

    /** upright, undistorted preview while the phone lies on its side */
    private void turn() {
        int w = view.getWidth(), h = view.getHeight(); if (w == 0) return;
        int r = getWindowManager().getDefaultDisplay().getRotation(); Matrix m = new Matrix(); float cx = w/2f, cy = h/2f;
        RectF v = new RectF(0, 0, w, h), b = new RectF(0, 0, 1080, 1440); b.offset(cx-b.centerX(), cy-b.centerY());
        m.setRectToRect(v, b, Matrix.ScaleToFit.FILL); float s = Math.min(w/1440f, h/1080f); m.postScale(s, s, cx, cy);
        m.postRotate(r == Surface.ROTATION_270 ? 90 : -90, cx, cy); view.setTransform(m);
    }
    private synchronized void open() {
        if (camera != null) return;
        try {
            CameraManager cm = getSystemService(CameraManager.class); String chosen = null;
            for (String id : cm.getCameraIdList()) {
                CameraCharacteristics c = cm.getCameraCharacteristics(id); int[] caps = c.get(CameraCharacteristics.REQUEST_AVAILABLE_CAPABILITIES);
                boolean ok = false, manual = false;
                for (int x : caps) { ok |= x == CameraCharacteristics.REQUEST_AVAILABLE_CAPABILITIES_RAW; manual |= x == CameraCharacteristics.REQUEST_AVAILABLE_CAPABILITIES_MANUAL_SENSOR; }
                Integer cfa = c.get(CameraCharacteristics.SENSOR_INFO_COLOR_FILTER_ARRANGEMENT);
                if (c.get(CameraCharacteristics.LENS_FACING) == CameraCharacteristics.LENS_FACING_BACK && ok && manual && cfa != null && cfa <= 3) { chosen = id; info = c; break; }
            }
            if (chosen == null) { say(getString(R.string.noraw)); return; }
            size = Collections.max(Arrays.asList(info.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP).getOutputSizes(ImageFormat.RAW_SENSOR)), Comparator.comparingLong(s -> (long) s.getWidth()*s.getHeight()));
            raw = ImageReader.newInstance(size.getWidth(), size.getHeight(), ImageFormat.RAW_SENSOR, 4); turn();
            cm.openCamera(chosen, new CameraDevice.StateCallback() {
                public void onOpened(CameraDevice d) { camera = d; start(); }
                public void onDisconnected(CameraDevice d) { d.close(); camera = null; ready = false; }
                public void onError(CameraDevice d, int e) { d.close(); camera = null; ready = false; trouble(e); }
            }, handler);
        } catch (CameraAccessException | SecurityException e) { trouble(e.getMessage()); }
    }
    private void start() {
        try {
            SurfaceTexture t = view.getSurfaceTexture(); t.setDefaultBufferSize(1440, 1080); preview = new Surface(t);
            camera.createCaptureSession(Arrays.asList(preview, raw.getSurface()), new CameraCaptureSession.StateCallback() {
                public void onConfigured(CameraCaptureSession s) { session = s; try { repeat(); ready = true; } catch (Exception e) { trouble(e); } }
                public void onConfigureFailed(CameraCaptureSession s) { say(getString(R.string.noraw)); }
            }, handler);
        } catch (CameraAccessException e) { trouble(e.getMessage()); }
    }
    private void repeat() throws CameraAccessException {
        CaptureRequest.Builder r = camera.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW); r.addTarget(preview);
        r.set(CaptureRequest.CONTROL_ZOOM_RATIO, 1f); r.set(CaptureRequest.FLASH_MODE, CaptureRequest.FLASH_MODE_OFF);
        if (focusLocked < 0) r.set(CaptureRequest.CONTROL_AF_MODE, CaptureRequest.CONTROL_AF_MODE_CONTINUOUS_PICTURE);
        else { r.set(CaptureRequest.CONTROL_AF_MODE, CaptureRequest.CONTROL_AF_MODE_OFF); r.set(CaptureRequest.LENS_FOCUS_DISTANCE, focusLocked); }
        session.setRepeatingRequest(r.build(), new CameraCaptureSession.CaptureCallback() {
            @Override public void onCaptureCompleted(CameraCaptureSession s, CaptureRequest q, TotalCaptureResult t) { Float d = t.get(CaptureResult.LENS_FOCUS_DISTANCE); if (d != null) focusNow = d; }
        }, handler);
    }

    /** sums n identical RAW frames of an area of the sensor; step 2 skips every other colour cell */
    private void shoot(int iso, long ns, int n, int x, int y, int w, int h, int step, OutputStream o) throws Exception {
        if (!ready) throw new IOException("camera not ready");
        if (n < 1 || n > 32 || step < 1 || step > 4) throw new IOException("bad request");
        if (w <= 0) { x = 0; y = 0; w = size.getWidth(); h = size.getHeight(); }
        final int X = Math.max(0, x) & ~1, Y = Math.max(0, y) & ~1, W = Math.min(w, size.getWidth()-X) & ~1, H = Math.min(h, size.getHeight()-Y) & ~1;
        if (W < 2 || H < 2) throw new IOException("bad area");
        final int OW = (W/2+step-1)/step*2, OH = (H/2+step-1)/step*2, skip = discard, all = n+skip;
        final int[] sum = new int[OW*OH]; final CountDownLatch pictures = new CountDownLatch(all), results = new CountDownLatch(all);
        final TotalCaptureResult[] last = new TotalCaptureResult[1]; final String[] fault = new String[1]; final short[] row = new short[W]; final int[] count = {0};
        Image old; while ((old = raw.acquireLatestImage()) != null) old.close();
        raw.setOnImageAvailableListener(r -> {
            try (Image im = r.acquireNextImage()) {
                if (im == null) return;
                if (count[0]++ >= skip) {
                    Image.Plane p = im.getPlanes()[0]; ShortBuffer sb = p.getBuffer().order(ByteOrder.nativeOrder()).asShortBuffer(); int stride = p.getRowStride()/2;
                    for (int j = 0; j < OH; j++) {
                        sb.position((Y+(j/2)*2*step+(j&1))*stride+X); sb.get(row, 0, W); int k = j*OW;
                        for (int i = 0; i < OW; i++) sum[k+i] += row[(i>>1)*2*step+(i&1)] & 0xffff;
                    }
                }
                pictures.countDown();
            } catch (RuntimeException e) { fault[0] = e.toString(); }
        }, handler);
        CaptureRequest.Builder b = camera.createCaptureRequest(CameraDevice.TEMPLATE_MANUAL); b.addTarget(raw.getSurface());
        b.set(CaptureRequest.CONTROL_MODE, CaptureRequest.CONTROL_MODE_OFF); b.set(CaptureRequest.CONTROL_AE_MODE, CaptureRequest.CONTROL_AE_MODE_OFF);
        b.set(CaptureRequest.CONTROL_AWB_MODE, CaptureRequest.CONTROL_AWB_MODE_OFF); b.set(CaptureRequest.CONTROL_AF_MODE, CaptureRequest.CONTROL_AF_MODE_OFF);
        b.set(CaptureRequest.LENS_FOCUS_DISTANCE, focusLocked >= 0 ? focusLocked : focusNow); b.set(CaptureRequest.CONTROL_ZOOM_RATIO, 1f); b.set(CaptureRequest.FLASH_MODE, CaptureRequest.FLASH_MODE_OFF);
        b.set(CaptureRequest.SENSOR_SENSITIVITY, iso); b.set(CaptureRequest.SENSOR_EXPOSURE_TIME, ns); b.set(CaptureRequest.SENSOR_FRAME_DURATION, Math.max(ns, 40000000L));
        CameraCaptureSession.CaptureCallback cb = new CameraCaptureSession.CaptureCallback() {
            @Override public void onCaptureCompleted(CameraCaptureSession s, CaptureRequest q, TotalCaptureResult t) { last[0] = t; results.countDown(); }
            @Override public void onCaptureFailed(CameraCaptureSession s, CaptureRequest q, CaptureFailure f) { fault[0] = "capture failed " + f.getReason(); }
        };
        // at most three in flight: there is room for four RAW pictures
        for (int i = 0; i < all; i++) {
            session.capture(b.build(), cb, handler); long end = SystemClock.elapsedRealtime()+4000; int left = i == all-1 ? 0 : all-1-i+2;
            while (pictures.getCount() > left || results.getCount() > left) { if (fault[0] != null) throw new IOException(fault[0]); if (SystemClock.elapsedRealtime() > end) throw new IOException("no answer from the camera"); Thread.sleep(2); }
        }
        TotalCaptureResult t = last[0]; float[] black = t.get(CaptureResult.SENSOR_DYNAMIC_BLACK_LEVEL); BlackLevelPattern bp = info.get(CameraCharacteristics.SENSOR_BLACK_LEVEL_PATTERN);
        if (black == null) { black = new float[4]; for (int i = 0; i < 4 && bp != null; i++) black[i] = bp.getOffsetForIndex(i%2, i/2); }
        Integer white = t.get(CaptureResult.SENSOR_DYNAMIC_WHITE_LEVEL); if (white == null) white = info.get(CameraCharacteristics.SENSOR_INFO_WHITE_LEVEL);
        int shift = 0; while ((((long) white*n) >> shift) > 65535) shift++;
        Integer boost = t.get(CaptureResult.CONTROL_POST_RAW_SENSITIVITY_BOOST);
        o.write(("ok w=" + OW + " h=" + OH + " n=" + n + " shift=" + shift + " iso=" + t.get(CaptureResult.SENSOR_SENSITIVITY) + " ns=" + t.get(CaptureResult.SENSOR_EXPOSURE_TIME)
            + " cfa=" + info.get(CameraCharacteristics.SENSOR_INFO_COLOR_FILTER_ARRANGEMENT) + " white=" + white + " black=" + black[0] + "," + black[1] + "," + black[2] + "," + black[3] + "\n").getBytes());
        ByteBuffer out = ByteBuffer.allocate(OW*OH*2).order(ByteOrder.LITTLE_ENDIAN); for (int v : sum) out.putShort((short) (v >> shift)); o.write(out.array()); o.flush();
    }

    /** only the computer at the other end of the cable gets in (adb runs as "shell"); other apps are refused */
    private void serve() {
        try { server = new LocalServerSocket("pdc.camera"); } catch (IOException e) { trouble(e.getMessage()); return; }
        while (!isDestroyed()) {
            try (LocalSocket s = server.accept()) { int uid = s.getPeerCredentials().getUid(); if (uid == 2000 || uid == 0) talk(s); } catch (Exception e) { if (isDestroyed()) return; SystemClock.sleep(50); }
            discard = 0; focusLocked = -1; try { if (ready) repeat(); } catch (Exception e) { }
            if (!isDestroyed()) welcome();
        }
    }
    private static String line(InputStream in) throws IOException {
        ByteArrayOutputStream b = new ByteArrayOutputStream(); int c;
        while ((c = in.read()) != '\n') { if (c < 0) return null; if (b.size() > 600) throw new IOException("line too long"); b.write(c); }
        return b.toString("UTF-8");
    }
    private void talk(LocalSocket s) throws Exception {
        InputStream in = new BufferedInputStream(s.getInputStream()); OutputStream o = new BufferedOutputStream(s.getOutputStream(), 1 << 16); String a;
        o.write(("PDC " + PROTOCOL + " " + Build.MANUFACTURER + " " + Build.MODEL + "\n").getBytes("UTF-8")); o.flush(); say(getString(R.string.connected));
        while ((a = line(in)) != null) {
            try {
                String[] c = a.split(" ");
                if (c[0].equals("shoot")) { shoot(Integer.parseInt(c[1]), Long.parseLong(c[2]), Integer.parseInt(c[3]), Integer.parseInt(c[4]), Integer.parseInt(c[5]), Integer.parseInt(c[6]), Integer.parseInt(c[7]), Integer.parseInt(c[8]), o); continue; }
                String extra = "";
                if (c[0].equals("say")) say(a.substring(4));
                else if (c[0].equals("lock")) { focusLocked = focusNow; repeat(); Thread.sleep(300); session.stopRepeating(); discard = 1; }   // the automatic preview disturbs manual captures
                else if (c[0].equals("free")) { focusLocked = -1; discard = 0; repeat(); }
                else if (c[0].equals("info")) {
                    if (ready) { Range<Integer> i = info.get(CameraCharacteristics.SENSOR_INFO_SENSITIVITY_RANGE); Range<Long> e = info.get(CameraCharacteristics.SENSOR_INFO_EXPOSURE_TIME_RANGE); extra = " iso0=" + i.getLower() + " iso1=" + i.getUpper() + " longest=" + e.getUpper(); }
                } else throw new IOException("unknown command");
                o.write(("ok ready=" + ready + extra + "\n").getBytes()); o.flush();
            } catch (Exception e) { o.write(("error " + e.toString().replace('\n', ' ') + "\n").getBytes()); o.flush(); }
        }
    }
}
