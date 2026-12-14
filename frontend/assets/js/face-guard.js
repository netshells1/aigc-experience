/* Front-face guard via MediaPipe Face Landmarker (Apache-2.0) */
(() => {
  const CDN = 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.18';
  const WASM = `${CDN}/wasm`;
  const MODEL =
    'https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task';

  // Very loose side face; no extra pitch (up/down) gating
  const MAX_YAW = 0.58;
  const MAX_ROLL = 0.55;
  const MIN_FACE_SIZE = 0.08;
  const MIN_SCORE = 0.35;
  const MIN_EYE_SPAN_RATIO = 0.05;

  let FaceLandmarker = null;
  let FilesetResolver = null;
  let landmarker = null;
  let mode = null; // 'IMAGE' | 'VIDEO'
  let loading = null;
  let raf = 0;
  let lastVideoTs = -1;
  let videoCb = null;
  let videoEl = null;

  function dist(a, b) {
    return Math.hypot(a.x - b.x, a.y - b.y);
  }

  function assessLandmarks(landmarks) {
    if (!landmarks || landmarks.length < 200) {
      return { ok: false, reason: 'noface', yaw: 1, size: 0 };
    }
    const nose = landmarks[1];
    const leftCheek = landmarks[234] || landmarks[93];
    const rightCheek = landmarks[454] || landmarks[323];
    const forehead = landmarks[10];
    const chin = landmarks[152];
    const leftEye = landmarks[33];
    const rightEye = landmarks[263];
    if (!nose || !leftCheek || !rightCheek || !forehead || !chin || !leftEye || !rightEye) {
      return { ok: false, reason: 'noface', yaw: 1, size: 0 };
    }

    const faceW = Math.abs(rightCheek.x - leftCheek.x);
    const faceH = Math.abs(chin.y - forehead.y);
    const size = Math.max(faceW, faceH);
    if (size < MIN_FACE_SIZE) {
      return { ok: false, reason: 'small', yaw: 0, size };
    }

    const midX = (leftCheek.x + rightCheek.x) / 2;
    const yaw = faceW > 0.001 ? (nose.x - midX) / faceW : 1;
    const eyeLine = rightEye.y - leftEye.y;
    const eyeSpan = Math.max(0.001, dist(leftEye, rightEye));
    const roll = eyeLine / eyeSpan;

    // Reject only strong profile; mild side / up-down OK
    if (eyeSpan < faceW * MIN_EYE_SPAN_RATIO) {
      return { ok: false, reason: 'side', yaw, size };
    }
    if (Math.abs(yaw) > MAX_YAW) {
      return { ok: false, reason: 'side', yaw, size };
    }
    if (Math.abs(roll) > MAX_ROLL) {
      return { ok: false, reason: 'tilt', yaw, size };
    }
    return { ok: true, reason: 'ok', yaw, size };
  }

  function assessResult(result) {
    const faces = result?.faceLandmarks || [];
    if (!faces.length) return { ok: false, reason: 'noface', yaw: 1, size: 0 };
    // Prefer largest face
    let best = null;
    faces.forEach((lm) => {
      const a = assessLandmarks(lm);
      if (!best || a.size > best.size) best = a;
    });
    return best || { ok: false, reason: 'noface', yaw: 1, size: 0 };
  }

  async function ensureLib() {
    if (FaceLandmarker && FilesetResolver) return;
    const mod = await import(`${CDN}/+esm`);
    FaceLandmarker = mod.FaceLandmarker;
    FilesetResolver = mod.FilesetResolver;
  }

  async function ensureLandmarker(nextMode) {
    await ensureLib();
    if (!landmarker) {
      loading = (async () => {
        const vision = await FilesetResolver.forVisionTasks(WASM);
        landmarker = await FaceLandmarker.createFromOptions(vision, {
          baseOptions: {
            modelAssetPath: MODEL,
            delegate: 'GPU',
          },
          runningMode: nextMode,
          numFaces: 2,
          minFaceDetectionConfidence: MIN_SCORE,
          minFacePresenceConfidence: MIN_SCORE,
          minTrackingConfidence: 0.5,
        });
        mode = nextMode;
      })();
      await loading;
      loading = null;
      return landmarker;
    }
    if (mode !== nextMode) {
      await landmarker.setOptions({ runningMode: nextMode });
      mode = nextMode;
    }
    return landmarker;
  }

  function loadImageElement(src) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => resolve(img);
      img.onerror = () => reject(new Error('image load failed'));
      img.src = src;
    });
  }

  async function checkImageSource(src) {
    try {
      const lm = await ensureLandmarker('IMAGE');
      const img = await loadImageElement(src);
      // Downscale huge images for speed via canvas
      const maxSide = 960;
      let input = img;
      if (Math.max(img.naturalWidth, img.naturalHeight) > maxSide) {
        const scale = maxSide / Math.max(img.naturalWidth, img.naturalHeight);
        const c = document.createElement('canvas');
        c.width = Math.round(img.naturalWidth * scale);
        c.height = Math.round(img.naturalHeight * scale);
        c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
        input = c;
      }
      const result = lm.detect(input);
      return assessResult(result);
    } catch (err) {
      console.warn('[FaceGuard] checkImage failed', err);
      return { ok: false, reason: 'error', yaw: 1, size: 0, error: err };
    }
  }

  async function checkFile(file) {
    const url = URL.createObjectURL(file);
    try {
      return await checkImageSource(url);
    } finally {
      URL.revokeObjectURL(url);
    }
  }

  function stopVideo() {
    if (raf) cancelAnimationFrame(raf);
    raf = 0;
    videoCb = null;
    videoEl = null;
    lastVideoTs = -1;
  }

  async function startVideo(video, onUpdate) {
    stopVideo();
    videoEl = video;
    videoCb = onUpdate;
    try {
      await ensureLandmarker('VIDEO');
    } catch (err) {
      console.warn('[FaceGuard] video init failed', err);
      onUpdate?.({ ok: false, reason: 'error', yaw: 1, size: 0, error: err });
      return;
    }

    const tick = () => {
      raf = requestAnimationFrame(tick);
      if (!videoEl || videoEl.readyState < 2) return;
      const ts = performance.now();
      if (ts - lastVideoTs < 70) return; // ~14 fps
      lastVideoTs = ts;
      try {
        const result = landmarker.detectForVideo(videoEl, ts);
        const assessed = assessResult(result);
        videoCb?.(assessed);
      } catch (err) {
        videoCb?.({ ok: false, reason: 'error', yaw: 1, size: 0, error: err });
      }
    };
    raf = requestAnimationFrame(tick);
  }

  window.FaceGuard = {
    ready: () => ensureLandmarker('IMAGE').then(() => true).catch(() => false),
    checkFile,
    checkImageSource,
    startVideo,
    stopVideo,
  };
})();
