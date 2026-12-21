/* AIGC Experience — Lusion Editorial Showcase & 3D Flip System */
(() => {
  const STAGE_ORDER = ['home', 'capture', 'style', 'result'];
  const DEFAULT_SUBJECT = 'this person';
  const $ = (id) => document.getElementById(id);
  const qs = (s, el = document) => el.querySelector(s);
  const qsa = (s, el = document) => Array.from(el.querySelectorAll(s));

  const ARROW_DIAG_SVG = `<svg viewBox="0 0 16 16" fill="none" aria-hidden="true"><path d="M4.5 11.5l7-7M5.5 4.5h6v6" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
  const BTN_ARROW_SVG = `<svg class="btn-arrow" viewBox="0 0 16 16" fill="none" aria-hidden="true"><path d="M3 8h10M9 4l4 4-4 4" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round"/></svg>`;

  const I18N = {
    zh: {
      tagline: '一张照片，百种风格与动态大片',
      'hero.line': '一张照片 · 百种风格与动态大片',
      'hero.sub': '上传或现场拍摄人像，翻开视觉档案生成大片级风格照或动态视频。',
      'cta.start': '开始体验',
      'cta.pickup': '凭编号取件',
      'nav.back': '← 返回首页',
      'nav.reselectPhoto': '← 返回照片与模式选择',
      'capture.kicker': 'STEP 01 // PORTRAIT INPUT',
      'capture.title': '准备你的照片',
      'capture.sub': '上传一张正脸照，或使用摄像头拍摄。',
      'capture.choose': '选择创作方式',
      'capture.toPortrait': '精品写真',
      'capture.portraits': '本机生成 · 选择造型',
      'portraits.title': '选择写真造型',
      'portraits.sub': '选择喜欢的造型和场景，服饰和姿势会根据你的照片调整。',
      'capture.toImage': '风格照片',
      'capture.toVideo': '动态视频',
      'capture.styles': '选择风格',
      'capture.templates': '选择模板',
      'capture.preview': '人像预览',
      'upload.album': '本地相册',
      'upload.desktop': '桌面',
      'upload.downloads': '下载',
      'upload.pictures': '图片',
      'upload.up': '← 上一级',
      'upload.photos': '照片',
      'upload.folders': '文件夹',
      'upload.empty': '这里没有符合格式和大小要求的照片，可以换个位置看看。',
      'upload.loading': '正在读取照片…',
      'upload.failed': '无法预览',
      'upload.refresh': '刷新',
      'upload.title': '拖拽或点击上传人像照片',
      'upload.hint': 'JPG / PNG / WebP · 建议清晰正脸半身照',
      'upload.unavailable': '无法读取此文件夹，请换个位置或刷新重试。',
      'upload.outdated': '当前服务版本不支持选图，请用「一键启动.bat」打开新版体验页。',
      'upload.localOnly': '请在运行体验端的电脑上，通过 localhost 打开此页面选图。',
      'upload.offline': '暂时无法连接选图服务，请确认体验端已启动，再点「刷新」。',
      'upload.picker': '选择照片',
      'upload.select': '请选择一张照片',
      'upload.cancel': '取消',
      'upload.open': '打开',
      'upload.pasteHelp': '请先复制照片，再在此页按 Ctrl + V 粘贴。',
      'upload.missing': '照片无法读取，请刷新相册或选择其他照片。',
      'upload.invalid': '请选择 JPG、PNG、WebP 或 GIF 图片。',
      'upload.large': '照片超过 15 MB，请选择较小的图片。',
      'upload.or': '或者',
      'upload.camera': '打开摄像头现场拍摄',
      'upload.retake': '重拍',
      'upload.remove': '移除',
      'face.uploadHint': '上传后将自动校验正脸姿态',
      'face.checking': '正在检测正脸…',
      'face.ok': '已识别正脸',
      'face.noface': '未检测到人脸，请换一张正脸照片',
      'face.side': '请正对镜头，侧脸角度过大',
      'face.tilt': '请保持头部端正',
      'face.pitch': '仰头或低头太多，请平视镜头',
      'face.small': '请让脸离镜头更近一些',
      'face.error': '人脸检测暂不可用，请稍后重试',
      'face.looking': '正在检测正脸…',
      'face.liveOk': '已识别正脸，可以拍照',
      'face.liveBad': '未识别到正脸，无法拍照',
      'camera.title': 'LIVE CAMERA',
      'camera.switch': '切换镜头',
      'camera.capture': '拍摄照片',
      'camera.retake': '重拍',
      'camera.use': '确认使用',
      'camera.starting': '正在打开摄像头…',
      'camera.denied': '无法访问摄像头，请允许权限后重试',
      'camera.unsupported': '当前浏览器不支持摄像头',
      'styles.title': '选择视觉风格',
      'styles.sub': '选择一张样片，用你的照片生成同款风格。',
      'videos.title': '选择动态视频模板',
      'videos.sub': '选择一个模板，让你的照片动起来。',
      'styles.pick': '立即生成',
      'videos.pick': '生成视频',
      'deck.works': '款可选',
      'cat.all': '全部',
      'load.kicker': 'GENERATIVE SYNTHESIS IN PROGRESS',
      'load.skip': '跳过动画',
      'load.title': '正在生成图片…',
      'load.sceneTitle': '正在穿越风格宇宙',
      'load.preparing': '正在准备素材',
      'load.saving': '正在保存作品',
      'load.estimate': '预计进度',
      'load.interrupted': '生成连接中断，未收到结果。',
      'load.elapsed': '已等待 {seconds} 秒',
      'load.timeout': '等待生成服务响应超时。任务可能仍在后台处理。',
      'load.sub': '请稍候，约 10–30 秒',
      'load.videoTitle': '正在生成视频…',
      'load.videoSub': '视频渲染较慢，约需 30–90 秒，请勿关闭页面',
      'load.quick': '正在获取取件码',
      'result.pendingImage': '照片生成中',
      'result.pendingVideo': '视频生成中',
      'result.pending': '记下取件码，离开后也会继续生成。',
      'result.title': '生成完成',
      'result.sub': '现在可以下载作品，也可以稍后凭码取件。',
      'result.failedTitle': '生成失败',
      'result.failed': '请保留取件码，联系现场工作人员。',
      'result.elapsed': '已等待',
      'result.codeLabel': '取件码',
      'result.copy': '复制',
      'result.download': '下载照片',
      'result.downloadVideo': '下载视频',
      'result.copied': '已复制 ✓',
      'result.copyManually': '请手动复制',
      'result.again': '再试一款',
      'result.home': '回到首页',
      'mode.demo': '演示模式',
    },
    en: {
      tagline: 'One portrait, infinite aesthetics & motion',
      'hero.line': 'One portrait · infinite aesthetics & motion',
      'hero.sub': 'Upload or capture a portrait, flip the visual archive to synthesize stylized art or cinema motion.',
      'cta.start': 'Enter Studio',
      'cta.pickup': 'Archive Pickup',
      'nav.back': '← Back Home',
      'nav.reselectPhoto': '← Back to Portrait & Mode',
      'capture.kicker': 'STEP 01 // PORTRAIT INPUT',
      'capture.title': 'Your Portrait',
      'capture.sub': 'Upload a front-facing photo or use the camera.',
      'capture.choose': 'Choose what to create',
      'capture.toPortrait': 'Portraits',
      'capture.portraits': 'Local · Pick a look',
      'portraits.title': 'Choose a portrait',
      'portraits.sub': 'Choose a look and setting. The outfit and pose will adapt to your photo.',
      'capture.toImage': 'Stylized photo',
      'capture.toVideo': 'Motion video',
      'capture.styles': 'Choose a style',
      'capture.templates': 'Choose a template',
      'capture.preview': 'Portrait preview',
      'upload.album': 'Album',
      'upload.desktop': 'Desktop',
      'upload.downloads': 'Downloads',
      'upload.pictures': 'Pictures',
      'upload.up': '← Up',
      'upload.photos': 'Photos',
      'upload.folders': 'Folders',
      'upload.empty': 'No supported photos here. Try another folder.',
      'upload.loading': 'Reading photos…',
      'upload.failed': 'No preview',
      'upload.refresh': 'Refresh',
      'upload.title': 'Drag & drop or click to upload',
      'upload.hint': 'JPG / PNG / WebP · Clear front-facing portrait',
      'upload.unavailable': 'Cannot open this folder. Refresh or choose another location.',
      'upload.outdated': 'This server does not support photo browsing. Open the latest version with 一键启动.bat.',
      'upload.localOnly': 'Open this page on the studio computer using localhost to browse photos.',
      'upload.offline': 'Photo service unavailable. Check that the studio is running, then refresh.',
      'upload.picker': 'Choose a photo',
      'upload.select': 'Select a photo to open',
      'upload.cancel': 'Cancel',
      'upload.open': 'Open',
      'upload.pasteHelp': 'Copy a photo, then press Ctrl + V here.',
      'upload.missing': 'Cannot read this photo. Refresh or try another.',
      'upload.invalid': 'Choose a JPG, PNG, WebP or GIF image.',
      'upload.large': 'Choose a photo smaller than 15 MB.',
      'upload.or': 'or',
      'upload.camera': 'Open Live Camera',
      'upload.retake': 'Retake',
      'upload.remove': 'Remove',
      'face.uploadHint': 'Front-face pose is verified automatically',
      'face.checking': 'Checking front face…',
      'face.ok': 'Front face verified',
      'face.noface': 'No face detected — please use a front portrait',
      'face.side': 'Please face the camera directly',
      'face.tilt': 'Please keep your head level',
      'face.pitch': 'Look straight toward the lens',
      'face.small': 'Move closer so your face fills more of the frame',
      'face.error': 'Face check unavailable, try again shortly',
      'face.looking': 'Detecting front face…',
      'face.liveOk': 'Front face verified — ready to capture',
      'face.liveBad': 'Align front face to unlock shutter',
      'camera.title': 'LIVE CAMERA',
      'camera.switch': 'Switch Lens',
      'camera.capture': 'Capture',
      'camera.retake': 'Retake',
      'camera.use': 'Use Portrait',
      'camera.starting': 'Starting camera…',
      'camera.denied': 'Camera permission denied',
      'camera.unsupported': 'Camera unsupported in this browser',
      'styles.title': 'Image styles',
      'styles.sub': 'Choose a sample to apply its style to your photo.',
      'videos.title': 'Motion templates',
      'videos.sub': 'Choose a template to animate your photo.',
      'styles.pick': 'Generate image',
      'videos.pick': 'Generate video',
      'deck.works': 'WORKS',
      'cat.all': 'All',
      'load.kicker': 'GENERATIVE SYNTHESIS IN PROGRESS',
      'load.skip': 'Skip animation',
      'load.title': 'Generating image…',
      'load.sceneTitle': 'Crossing the styleverse',
      'load.preparing': 'Preparing source material',
      'load.saving': 'Saving your work',
      'load.estimate': 'Estimated progress',
      'load.interrupted': 'Connection closed before the result arrived.',
      'load.elapsed': 'Waiting for {seconds} seconds',
      'load.timeout': 'The generation service did not respond in time. The task may still finish.',
      'load.sub': 'Please wait 10–30 seconds',
      'load.videoTitle': 'Generating video…',
      'load.videoSub': 'Cinema video synthesis takes ~30–90 seconds',
      'load.quick': 'Getting your pickup code',
      'result.pendingImage': 'Creating photo',
      'result.pendingVideo': 'Creating video',
      'result.pending': 'Save your pickup code. You can leave while we finish your work.',
      'result.title': 'Your work is ready',
      'result.sub': 'Download it now or use your code to pick it up later.',
      'result.failedTitle': 'Generation failed',
      'result.failed': 'Keep your pickup code and ask a staff member for help.',
      'result.elapsed': 'Elapsed',
      'result.codeLabel': 'Pickup code',
      'result.copy': 'Copy',
      'result.download': 'Download Photo',
      'result.downloadVideo': 'Download Video',
      'result.copied': 'Copied ✓',
      'result.copyManually': 'Copy manually',
      'result.again': 'Try Another',
      'result.home': 'Back Home',
      'mode.demo': 'Demo mode',
    },
  };

  let LANG = 'zh';
  const t = (k) => (I18N[LANG] && I18N[LANG][k]) || I18N.zh[k] || k;

  let STYLES = [];
  let localImagePrompts = {};
  let CATEGORIES = [];
  let VIDEO_TEMPLATES = [];
  let VIDEO_CATEGORIES = [];

  let mediaMode = 'image'; // 'image' | 'video'
  let imageFile = null;
  let imageUrl = null;
  let activeCategory = 'all';
  let selectedStyle = null;
  let serverHealth = {
    image_mode: '',
    video_mode: '',
    model: '',
    video_model: '',
    pickup_url: 'http://localhost:8001',
  };

  function pickupHomeUrl() {
    const base = (serverHealth.pickup_url || 'http://localhost:8001').replace(/\/$/, '');
    return `${base}/portrait`;
  }

  function applyPickupLinks() {
    const href = pickupHomeUrl();
    qsa('.js-pickup-link, a[href="/pickup"], a[href="/pickup.html"]').forEach((a) => {
      a.href = href;
      a.target = '_blank';
      a.rel = 'noopener';
    });
  }
  let lastResultData = null;

  let currentStage = 'home';
  let transitioning = false;
  const reducedTransitMotion = matchMedia('(prefers-reduced-motion: reduce)');
  let cardObserver;
  let previewObserver;

  let cameraStream = null;
  let cameraFacing = 'user';
  let cameraBlob = null;
  let cameraFaceOk = false;
  let faceWarm = null;

  /* ---------- Lusion Kinetic Pill Button Enhancer ---------- */
  function setButtonText(btn, label) {
    if (!btn) return;
    if (btn.dataset.lusionBtn !== '1') {
      btn.innerHTML = `
        <span class="btn-fill" aria-hidden="true"></span>
        <span class="btn-roller">
          <span class="btn-text-top"></span>
          <span class="btn-text-bot" aria-hidden="true"></span>
        </span>
        <span class="btn-tail" aria-hidden="true">
          <i class="btn-dot"></i>
          ${BTN_ARROW_SVG}
        </span>`;
      btn.dataset.lusionBtn = '1';
    }
    const top = qs('.btn-text-top', btn);
    const bot = qs('.btn-text-bot', btn);
    if (top) top.textContent = label;
    if (bot) bot.textContent = label;
  }

  function initLusionButtons() {
    qsa('.btn').forEach((btn) => {
      const text = btn.dataset.i18n ? t(btn.dataset.i18n) : btn.textContent.trim();
      setButtonText(btn, text);
    });
  }

  /* ---------- Data fetching ---------- */
  async function fetchCatalogs(langCode) {
    const l = langCode === 'en' ? 'en' : 'zh';
    await Promise.all([
      fetch('/api/styles?lang=' + l)
        .then((r) => r.json())
        .then((data) => {
          STYLES = data.styles || [];
          CATEGORIES = data.categories || [];
        })
        .catch((e) => console.error(e)),
      fetch('/api/video-templates?lang=' + l)
        .then((r) => r.json())
        .then((data) => {
          VIDEO_TEMPLATES = data.templates || [];
          VIDEO_CATEGORIES = data.categories || [];
        })
        .catch((e) => console.error(e)),
    ]);
  }

  /* ---------- i18n / split text ---------- */
  function splitText(el) {
    if (!el || el.dataset.split === '1') return;
    const text = el.textContent;
    el.textContent = '';
    el.classList.add('split');
    [...text].forEach((ch, i) => {
      const s = document.createElement('span');
      s.textContent = ch === ' ' ? '\u00A0' : ch;
      s.style.animationDelay = `${i * 0.016}s`;
      el.appendChild(s);
    });
    el.dataset.split = '1';
  }

  function modelNameFor(kind) {
    const id = kind === 'video' ? serverHealth.video_model : serverHealth.model;
    const names = {
      'Qwen-Image-2.1-Turbo': 'Qwen 2.1 Turbo',
      'Wan2.2-TI2V-5B': LANG === 'zh' ? '通义万相 2.2 5B' : 'Wan 2.2 5B',
      jm_image_model_lib_26_f: LANG === 'zh' ? '图片模型 2.6 Flash' : 'Image 2.6 Flash',
      high_aes_general_v50_flash: 'Seedream 5.0 Flash',
      'seedance_2.5_flash': 'Seedance 2.5 Flash',
      'seedance_2.0_fast_vip': 'Seedance 2.0 Fast',
    };
    return names[id] || '';
  }

  function updateModeBadge() {
    $('toPortraitBtn').hidden = !STYLES.some(s => s.category === 'portrait');
    if (serverHealth.video_mode === 'wan_local') {
      qs('#toVideoBtn .mode-copy span').textContent = LANG === 'zh' ? '本机生成 · 选择模板' : 'Local · Pick a template';
    }
    if (serverHealth.image_mode === 'qwen_local') {
      qs('#toStyleBtn .mode-copy span').textContent = LANG === 'zh' ? '本机生成 · 选择风格' : 'Local · Pick a style';
      if (['dreamina', 'ark'].includes(serverHealth.video_mode)) {
        qs('#toVideoBtn .mode-copy span').textContent = LANG === 'zh' ? '在线生成 · 选择模板' : 'Online · Pick a template';
      }
    }
    const result = currentStage === 'result' && lastResultData;
    const kind = result?.media_type || mediaMode;
    const provider = result?.mode || (kind === 'video' ? serverHealth.video_mode : serverHealth.image_mode);
    const demo = currentStage === 'result' || currentStage === 'style'
      ? provider === 'demo'
      : serverHealth.video_mode === 'demo' && serverHealth.image_mode === 'demo';
    $('modeBadge').hidden = !demo;
  }

  function updateDeckHeader() {
    const isVideo = mediaMode === 'video';
    const isPortrait = !isVideo && activeCategory === 'portrait';
    const section = isVideo ? 'videos' : isPortrait ? 'portraits' : 'styles';
    $('deckKicker').textContent = isVideo ? 'STEP 02 // MOTION TEMPLATES'
      : isPortrait ? 'STEP 02 // PORTRAIT STUDIO' : 'STEP 02 // STYLE ARCHIVE';
    const title = $('deckTitle');
    const sub = $('deckSub');
    if (sub) sub.textContent = t(section + '.sub');
    if (sub && isVideo && serverHealth.video_mode === 'wan_local') {
      sub.textContent = LANG === 'zh' ? '通义万相本机生成 5 秒视频，预览动作仅供参考。'
        : 'Wan generates a 5-second clip locally. Preview motions may vary.';
    }
    if (title) {
      title.dataset.split = '0';
      title.textContent = t(section + '.title');
      if (currentStage === 'style') splitText(title);
    }
  }

  async function applyLang({ reloadCatalogs = false } = {}) {
    const saved = localStorage.getItem('aigc_experience_lang');
    LANG = saved || ((navigator.language || 'zh').toLowerCase().startsWith('zh') ? 'zh' : 'en');
    document.documentElement.lang = LANG === 'zh' ? 'zh-CN' : 'en';
    if (reloadCatalogs) {
      await fetchCatalogs(LANG);
    }
    qsa('[data-i18n]').forEach((el) => {
      const val = t(el.dataset.i18n);
      if (el.classList.contains('btn')) {
        setButtonText(el, val);
      } else {
        el.dataset.split = '0';
        el.textContent = val;
        if (el.classList.contains('js-split')) splitText(el);
      }
    });
    $('langZh').classList.toggle('on', LANG === 'zh');
    $('langEn').classList.toggle('on', LANG === 'en');
    $('preview').alt = t('capture.preview');
    document.title = `AIGC Experience · ${t('tagline')}`;
    updateDeckHeader();
    updateModeBadge();
    renderCategoryChips();
    renderStyles(false);
    if (lastResultData) fillResult(lastResultData, { reloadMedia: false });
  }

  /* ---------- Preloader ---------- */
  const PRELOADER_SEEN_KEY = 'aigc_experience_preloader_seen';

  function hasSeenPreloader() {
    try { return sessionStorage.getItem(PRELOADER_SEEN_KEY) === '1'; }
    catch { return false; }
  }

  function markPreloaderSeen() {
    try {
      sessionStorage.setItem(PRELOADER_SEEN_KEY, '1');
      localStorage.removeItem(PRELOADER_SEEN_KEY);
    } catch { /* ignore */ }
  }

  function runPreloader() {
    return new Promise((resolve) => {
      const bar = qs('#preloader .bar > i');
      const digits = qsa('#preloader .digit span');
      if (!bar || !digits.length) { resolve(); return; }
      const obj = { p: 0 };
      gsap.to(obj, {
        p: 100,
        duration: 2.0,
        ease: 'power2.inOut',
        onUpdate: () => {
          const v = Math.floor(obj.p);
          bar.style.width = `${v}%`;
          const str = String(v).padStart(3, '0');
          digits.forEach((d, i) => {
            const n = Number(str[i]);
            gsap.to(d, { yPercent: -n * 10, duration: 0.18, ease: 'power2.out', overwrite: true });
          });
        },
        onComplete: () => resolve(),
      });
    });
  }

  function revealApp({ skipPreloader = false } = {}) {
    return new Promise((resolve) => {
      const pre = document.getElementById('preloader');
      document.body.classList.add('is-ready');

      if (skipPreloader) {
        if (pre) pre.remove();
        gsap.set('.app, .topbar, #stage-home .hero-brand, #stage-home .hero-line, #stage-home .stage-sub, #stage-home .cta-row', {
          clearProps: 'opacity,transform,y',
          opacity: 1,
          y: 0,
        });
        resolve();
        return;
      }

      gsap.set('.topbar', { y: -12, opacity: 0 });
      gsap.set('#stage-home .hero-brand', { y: 28, opacity: 0 });
      gsap.set('#stage-home .hero-line, #stage-home .stage-sub, #stage-home .cta-row', { y: 18, opacity: 0 });

      if (pre) pre.classList.add('hide');
      gsap.to('.app', { opacity: 1, duration: 0.55, ease: 'power2.out' });
      gsap.to('.topbar', { y: 0, opacity: 1, duration: 0.65, ease: 'power3.out', delay: 0.05 });
      gsap.to('#stage-home .hero-brand', { y: 0, opacity: 1, duration: 0.8, ease: 'power4.out', delay: 0.08 });
      gsap.to('#stage-home .hero-line, #stage-home .stage-sub, #stage-home .cta-row', {
        y: 0, opacity: 1, duration: 0.7, ease: 'power3.out', delay: 0.16, stagger: 0.06,
      });

      setTimeout(() => {
        if (pre && pre.isConnected) pre.remove();
        resolve();
      }, 720);
    });
  }

  function setupHeroBrandFlip() {
    const letters = qsa('#stage-home .hero-brand-word').flatMap((word) => {
      const spans = Array.from(word.textContent, (letter) => {
        const span = document.createElement('span');
        span.className = 'hero-brand-letter';
        span.textContent = letter;
        return span;
      });
      word.replaceChildren(...spans);
      return spans;
    });

    const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
    let lastIndex = -1;
    window.setInterval(() => {
      if (currentStage !== 'home' || transitioning || document.hidden || reducedMotion.matches) return;
      const choices = letters.length - Number(lastIndex >= 0);
      let index = Math.floor(Math.random() * choices);
      if (lastIndex >= 0 && index >= lastIndex) index += 1;
      lastIndex = index;
      letters[index].animate([
        { transform: 'perspective(2.5em) translateY(0) rotateX(0deg)', opacity: 1, easing: 'cubic-bezier(.55, 0, .85, .6)' },
        { offset: .46, transform: 'perspective(2.5em) translateY(-.38em) rotateX(55deg)', opacity: 0 },
        { offset: .46, transform: 'perspective(2.5em) translateY(.38em) rotateX(-55deg)', opacity: 0, easing: 'cubic-bezier(.18, .65, .35, 1)' },
        { transform: 'perspective(2.5em) translateY(0) rotateX(0deg)', opacity: 1 },
      ], { duration: 460 });
    }, 2400);
  }

  /* ---------- Cursor ---------- */
  function setupCursor() {
    if (matchMedia('(pointer: coarse)').matches) {
      document.body.classList.add('touch');
      return;
    }
    const dot = qs('.cursor');
    const ring = qs('.cursor-ring');
    const pos = { x: innerWidth / 2, y: innerHeight / 2 };
    const ringPos = { x: pos.x, y: pos.y };
    window.addEventListener('mousemove', (e) => {
      pos.x = e.clientX; pos.y = e.clientY;
      gsap.to(dot, { x: pos.x, y: pos.y, duration: 0.01 });
    });
    gsap.ticker.add(() => {
      ringPos.x += (pos.x - ringPos.x) * 0.16;
      ringPos.y += (pos.y - ringPos.y) * 0.16;
      gsap.set(ring, { x: ringPos.x, y: ringPos.y });
    });
    document.addEventListener('mousedown', () => document.body.classList.add('cursor-down'));
    document.addEventListener('mouseup', () => document.body.classList.remove('cursor-down'));
    qsa('a, button, .dropzone').forEach((el) => {
      el.addEventListener('mouseenter', () => document.body.classList.add('cursor-hover'));
      el.addEventListener('mouseleave', () => document.body.classList.remove('cursor-hover'));
    });
  }

  /* ---------- Magnetic buttons ---------- */
  function setupMagnetic() {
    qsa('.magnetic').forEach((wrap) => {
      const btn = wrap.querySelector('.btn') || wrap;
      wrap.addEventListener('mousemove', (e) => {
        const r = wrap.getBoundingClientRect();
        const x = e.clientX - (r.left + r.width / 2);
        const y = e.clientY - (r.top + r.height / 2);
        gsap.to(btn, { x: x * 0.22, y: y * 0.26, duration: 0.35, ease: 'power3.out' });
      });
      wrap.addEventListener('mouseleave', () => {
        gsap.to(btn, { x: 0, y: 0, duration: 0.6, ease: 'elastic.out(1,0.45)' });
      });
    });
  }

  /* ---------- Three.js background ---------- */
  function setupWebGL() {
    const canvas = $('webgl');
    if (!window.THREE || !canvas) return null;
    let renderer;
    try {
      renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
    } catch (_) {
      return null;
    }
    renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    renderer.setSize(innerWidth, innerHeight);
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(45, innerWidth / innerHeight, 0.1, 100);
    camera.position.set(0, 0, 8);

    const group = new THREE.Group();
    scene.add(group);

    const count = 420;
    const positions = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) {
      positions[i * 3] = (Math.random() - 0.5) * 18;
      positions[i * 3 + 1] = (Math.random() - 0.5) * 12;
      positions[i * 3 + 2] = (Math.random() - 0.5) * 10;
    }
    const pGeo = new THREE.BufferGeometry();
    pGeo.setAttribute('position', new THREE.BufferAttribute(positions, 3));
    const points = new THREE.Points(
      pGeo,
      new THREE.PointsMaterial({ color: 0x2af5ff, size: 0.018, transparent: true, opacity: 0.55 })
    );
    group.add(points);

    const torusMats = [
      { r: 2.9, opacity: 0.09, x: 2.2, y: 1.4, z: -2 },
      { r: 3.7, opacity: 0.05, x: -1.4, y: -0.2, z: -3 },
    ];
    const toruses = torusMats.map((cfg) => {
      const torus = new THREE.Mesh(
        new THREE.TorusGeometry(cfg.r, 0.01, 16, 120),
        new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: cfg.opacity })
      );
      torus.rotation.x = Math.PI / 2.6;
      torus.position.set(cfg.x, cfg.y, cfg.z);
      group.add(torus);
      return torus;
    });

    const mouse = { x: 0, y: 0 };
    window.addEventListener('mousemove', (e) => {
      mouse.x = (e.clientX / innerWidth) * 2 - 1;
      mouse.y = (e.clientY / innerHeight) * 2 - 1;
    });

    const state = { stageBoost: 0 };
    function setStageIndex(idx) {
      gsap.to(state, { stageBoost: idx * 0.35, duration: 1.1, ease: 'power3.inOut' });
      gsap.to(camera.position, { z: 8 - idx * 0.35, duration: 1.1, ease: 'power3.inOut' });
      gsap.to(group.rotation, { y: idx * 0.12, duration: 1.1, ease: 'power3.inOut' });
    }

    function onResize() {
      renderer.setSize(innerWidth, innerHeight);
      camera.aspect = innerWidth / innerHeight;
      camera.updateProjectionMatrix();
    }
    window.addEventListener('resize', onResize);

    gsap.ticker.add((time) => {
      toruses.forEach((torus, i) => {
        torus.rotation.z = time * (0.1 + i * 0.04) * (i % 2 ? -1 : 1);
      });
      points.rotation.y = time * 0.025;
      group.position.x += ((mouse.x * 0.35) - group.position.x) * 0.04;
      group.position.y += ((-mouse.y * 0.22 + state.stageBoost) - group.position.y) * 0.04;
      renderer.render(scene, camera);
    });

    return { setStageIndex };
  }

  /* ---------- Stages ---------- */
  function pauseResultVideo() {
    const vid = $('resultVideo');
    if (vid && !vid.paused) {
      try { vid.pause(); } catch (_) {}
    }
  }

  function updateStageFlags() {
    document.body.classList.toggle('on-home-stage', currentStage === 'home');
    document.body.classList.toggle('on-style-stage', currentStage === 'style');
    document.body.classList.toggle('on-result-stage', currentStage === 'result');
    const styleEl = $('stage-style');
    if (currentStage !== 'style' && styleEl) styleEl.scrollTop = 0;
    updateModeBadge();
  }

  function syncRail(animate = true) {
    const rail = $('stageRail');
    const y = isIntroStage(currentStage) ? 0 : -$(`stage-${currentStage}`).offsetTop;
    gsap.killTweensOf(rail);
    updateStageFlags();
    if (!animate) {
      transitioning = false;
      document.body.classList.remove('is-transitioning');
      gsap.set(rail, { y });
    } else {
      transitioning = true;
      document.body.classList.add('is-transitioning');
      gsap.to(rail, {
        y,
        duration: currentStage === 'capture' ? 0.5 : 1.1,
        ease: 'power4.inOut',
        onComplete: () => {
          transitioning = false;
          document.body.classList.remove('is-transitioning');
          updateStageFlags();
        },
      });
    }
  }

  function isIntroStage(stage) {
    return stage === 'home' || stage === 'capture';
  }

  function activateStage(stage) {
    if (currentStage === 'style' && stage !== 'style') stopTemplatePreviews();
    const moveFocus = $(`stage-${currentStage}`).contains(document.activeElement);
    const toIdx = STAGE_ORDER.indexOf(stage);
    currentStage = stage;
    if (stage !== 'capture' && $('photoPicker').open) $('photoPicker').close();
    qsa('.stage').forEach((el) => {
      const active = el.dataset.stage === stage;
      el.inert = !active;
      el.classList.toggle('active', active);
    });
    const nextStage = $(`stage-${stage}`);
    nextStage.scrollTop = 0;
    if (moveFocus) nextStage.focus({ preventScroll: true });
    updateStageFlags();
    if (window.__webgl) window.__webgl.setStageIndex(toIdx);
    qsa(`.stage[data-stage="${stage}"] .js-split`).forEach((el) => {
      if (el.dataset.split !== '1') splitText(el);
      qsa('span', el).forEach((s, i) => { s.style.animationDelay = `${0.06 + i * 0.016}s`; });
    });
    if (stage === 'style') {
      renderStyles(true);
    }
  }

  function goTo(stage, { animate = true, fromBackButton = false } = {}) {
    if (!STAGE_ORDER.includes(stage) || (animate && transitioning && !fromBackButton)) return;
    if (stage === 'result' && !window.__hasGeneratedResult) return;
    if (isIntroStage(stage)) {
      const withinIntro = isIntroStage(currentStage);
      const smooth = withinIntro && animate && !matchMedia('(prefers-reduced-motion: reduce)').matches;
      $('introScroll').scrollTo({
        top: $(`stage-${stage}`).offsetTop,
        behavior: smooth ? 'smooth' : 'instant',
      });
      if (withinIntro) return;
    }
    if (stage === currentStage) {
      if (stage === 'style') playCardEntrance();
      return;
    }
    if (currentStage === 'result') {
      stopTicketPoll();
      pauseResultVideo();
      $('resultVideo').removeAttribute('src');
      $('resultImage').removeAttribute('src');
      lastResultData = null;
    }
    activateStage(stage);
    syncRail(animate);
  }

  function enterModeAndStyle(nextMode) {
    if (!imageFile || transitioning || currentStage !== 'capture' || $('stage-loading').classList.contains('active')) return;
    mediaMode = nextMode === 'video' ? 'video' : 'image';
    activeCategory = nextMode === 'portrait' ? 'portrait' : 'all';
    selectedStyle = null;
    updateDeckHeader();
    renderCategoryChips();
    goTo('style', { animate: false });
  }

  function setupWheelNav() {
    const intro = $('introScroll');
    let wheelTarget = null;
    intro.addEventListener('scrollend', () => { wheelTarget = null; });
    intro.addEventListener('wheel', (e) => {
      if (!isIntroStage(currentStage) || e.ctrlKey || Math.abs(e.deltaX) >= Math.abs(e.deltaY)) return;
      const dest = e.deltaY > 0 ? 'capture' : 'home';
      if (wheelTarget === dest) {
        e.preventDefault();
        return;
      }
      const distance = Math.abs(e.deltaY) * (e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? intro.clientHeight : 1);
      const boundary = dest === 'capture' ? 0 : $('stage-capture').offsetTop;
      // A single mouse-wheel notch can otherwise snap straight back to the same page.
      if (!wheelTarget && (distance < 48 || Math.abs(intro.scrollTop - boundary) > 2)) return;
      e.preventDefault();
      wheelTarget = dest;
      goTo(dest);
    }, { passive: false });
    intro.addEventListener('scroll', () => {
      if (!isIntroStage(currentStage)) return;
      const stage = intro.scrollTop >= $('stage-capture').offsetTop / 2 ? 'capture' : 'home';
      if (stage !== currentStage) activateStage(stage);
    }, { passive: true });
    function navigateUp() {
      if (currentStage === 'result') returnToCatalog();
      else if (currentStage === 'style') goTo('capture', { fromBackButton: true });
    }
    let lastWheel = -Infinity;
    let upward = 0;
    let startedAtTop = false;
    window.addEventListener('wheel', (e) => {
      if (e.ctrlKey || transitioning || $('stage-loading').classList.contains('active') || $('cameraModal').classList.contains('open')) return;
      if (!['style', 'result'].includes(currentStage)) return;
      const list = $('stage-' + currentStage);
      const now = performance.now();
      if (now - lastWheel > 180 || e.deltaY >= 0) {
        startedAtTop = list.scrollTop <= 1 && e.deltaY < 0;
        upward = 0;
      }
      lastWheel = now;
      if (!startedAtTop || e.deltaY >= 0 || list.scrollTop > 1) return;
      const unit = e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? list.clientHeight : 1;
      upward -= e.deltaY * unit;
      if (upward >= 48) {
        startedAtTop = false;
        navigateUp();
      }
    }, { passive: true });

    for (const list of [$('stage-style'), $('stage-result')]) {
      let touchStart;
      list.addEventListener('touchstart', (e) => {
        touchStart = e.touches.length === 1 && list.scrollTop <= 1 ? e.touches[0] : null;
      }, { passive: true });
      list.addEventListener('touchend', (e) => {
        if (!touchStart) return;
        const down = e.changedTouches[0].clientY - touchStart.clientY;
        const across = Math.abs(e.changedTouches[0].clientX - touchStart.clientX);
        touchStart = null;
        if (down > 72 && down > across && list.scrollTop <= 1) navigateUp();
      }, { passive: true });
      list.addEventListener('touchcancel', () => { touchStart = null; });
    }
  }

  /* ---------- Upload / camera ---------- */
  function updatePortraitEditor() {
    const ready = Boolean(imageFile);
    $('uploadActions').classList.toggle('hidden', ready);
    $('editor').classList.toggle('hidden', !ready);
    $('previewFaceBadge').hidden = !ready || !window.FaceGuard;
    $('toPortraitBtn').disabled = !ready;
    $('toStyleBtn').disabled = !ready;
    $('toVideoBtn').disabled = !ready;
  }

  const albumPageSize = 6;
  let albumLocation = { source: 'desktop', folders: [] };
  let albumItems = { photos: [], folders: [] };
  let albumView = 'photos';
  let albumRequest;
  let albumImages;
  let albumPage = 0;
  let pickingPhoto = false;
  let selectedPhoto = null;

  function uploadHint(key, error = false) {
    const hint = $('photoPicker').open ? $('pickerStatus') : $('uploadFaceHint');
    hint.dataset.i18n = key;
    hint.textContent = t(key);
    hint.classList.toggle('error', error);
  }

  async function albumPost(action, body, signal) {
    const response = await fetch('/api/album/' + action, {
      method: 'POST', signal, cache: 'no-store',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    if (!response.ok) {
      const error = new Error('Album request failed');
      error.status = response.status;
      throw error;
    }
    return response;
  }

  function albumErrorKey(error, fallback) {
    if (error.status === 405) return 'upload.outdated';
    if (error.status === 403) return 'upload.localOnly';
    if (error.status >= 500 || error instanceof TypeError) return 'upload.offline';
    return fallback;
  }

  function resetAlbum() {
    albumRequest?.abort();
    albumImages?.abort();
    albumLocation = { source: 'desktop', folders: [] };
    albumItems = { photos: [], folders: [] };
    albumView = 'photos';
    albumPage = 0;
    selectedPhoto = null;
    uploadHint('face.uploadHint');
    $('pickerStatus').textContent = '';
    $('albumGrid').replaceChildren();
    $('albumPath').textContent = '';
  }

  async function fillThumbnail(button, photo, signal) {
    try {
      const response = await albumPost('photo', { ...photo, thumbnail: true }, signal);
      const blob = await response.blob();
      if (signal.aborted) return;
      const img = new Image();
      img.alt = photo.name;
      img.draggable = false;
      const url = URL.createObjectURL(blob);
      img.onload = img.onerror = () => URL.revokeObjectURL(url);
      img.src = url;
      button.append(img);
    } catch {
      if (signal.aborted) return;
      button.classList.add('album-failed');
      const label = document.createElement('span');
      label.dataset.i18n = 'upload.failed';
      label.textContent = t('upload.failed');
      button.append(label);
    }
  }

  function renderAlbum() {
    albumImages?.abort();
    albumImages = new AbortController();
    const grid = $('albumGrid');
    selectedPhoto = null;
    $('pickerOpen').disabled = true;
    uploadHint('upload.select');
    const albumNames = albumItems[albumView];
    const pages = Math.ceil(albumNames.length / albumPageSize);
    const other = albumView === 'photos' ? 'folders' : 'photos';
    const toggle = $('albumToggle');
    toggle.disabled = !albumItems[other].length;
    const category = toggle.disabled ? albumView : other;
    $('albumCategory').dataset.i18n = 'upload.' + category;
    $('albumCategory').textContent = t('upload.' + category);
    $('albumCount').textContent = albumItems[category].length || '';
    $('albumEmpty').classList.toggle('hidden', !!pages);
    grid.classList.toggle('hidden', !pages);
    $('albumPages').classList.toggle('hidden', pages < 2);
    $('albumPrev').disabled = albumPage === 0;
    $('albumNext').disabled = albumPage + 1 >= pages;
    $('albumPage').textContent = `${albumPage + 1} / ${pages}`;
    grid.replaceChildren();
    const start = albumPage * albumPageSize;
    for (const name of albumNames.slice(start, start + albumPageSize)) {
      const button = document.createElement('button');
      button.type = 'button';
      button.title = name;
      grid.append(button);
      if (albumView === 'folders') {
        button.className = 'album-folder';
        const label = document.createElement('span');
        label.textContent = name;
        button.append(label);
        button.addEventListener('click', () => refreshAlbum({
          source: albumLocation.source, folders: [...albumLocation.folders, name],
        }));
        continue;
      }
      const photo = { ...albumLocation, name };
      button.setAttribute('aria-pressed', 'false');
      fillThumbnail(button, photo, albumImages.signal);
      button.addEventListener('click', () => {
        if (pickingPhoto) return;
        selectedPhoto = photo;
        qsa('button', grid).forEach(el => el.setAttribute('aria-pressed', String(el === button)));
        $('pickerStatus').classList.remove('error');
        $('pickerStatus').textContent = name;
        $('pickerOpen').disabled = false;
      });
      button.addEventListener('dblclick', openSelectedPhoto);
    }
  }

  async function refreshAlbum(location = albumLocation, preferFolders = false) {
    albumRequest?.abort();
    albumRequest = new AbortController();
    const { signal } = albumRequest;
    albumLocation = location;
    qsa('[data-source]').forEach(btn => {
      btn.setAttribute('aria-pressed', String(btn.dataset.source === location.source));
    });
    $('albumLocation').classList.toggle('hidden', !location.folders.length);
    $('albumPath').textContent = location.folders.at(-1) || '';
    $('albumReload').disabled = true;
    albumItems = { photos: [], folders: [] };
    albumPage = 0;
    albumView = 'photos';
    renderAlbum();
    const hint = $('albumHint');
    hint.dataset.i18n = 'upload.loading';
    hint.textContent = t('upload.loading');
    try {
      const response = await albumPost('browse', location, signal);
      const items = await response.json();
      if (signal.aborted) return;
      albumItems = items;
      if (items.folders.length && (preferFolders || !items.photos.length)) albumView = 'folders';
      hint.dataset.i18n = 'upload.empty';
    } catch (error) {
      if (signal.aborted) return;
      hint.dataset.i18n = albumErrorKey(error, 'upload.unavailable');
    }
    hint.textContent = t(hint.dataset.i18n);
    renderAlbum();
    $('albumReload').disabled = false;
  }

  function canPickPhoto() {
    return currentStage === 'capture' && !imageFile && !pickingPhoto && !$('cameraModal').classList.contains('open');
  }

  function openSelectedPhoto() {
    const photo = selectedPhoto;
    if (!photo) return;
    pickPhoto(async () => {
      const response = await albumPost('photo', photo, albumRequest.signal);
      const blob = await response.blob();
      return new File([blob], photo.name, { type: blob.type });
    });
  }

  async function pickPhoto(getFile, errorKey = 'upload.missing') {
    if (!canPickPhoto()) return;
    const picker = $('photoPicker');
    const fromPicker = picker.open;
    pickingPhoto = true;
    picker.setAttribute('aria-busy', 'true');
    $('pickerOpen').disabled = true;
    $('cameraOpenBtn').disabled = true;
    try {
      const file = await getFile();
      if (fromPicker && !picker.open) return;
      if (!file) return uploadHint(errorKey, true);
      if (currentStage === 'capture') await handleFile(file, { fromPicker });
      if (imageFile && fromPicker) picker.close();
    } catch (error) {
      if (!fromPicker || picker.open) uploadHint(fromPicker ? albumErrorKey(error, errorKey) : errorKey, true);
    } finally {
      pickingPhoto = false;
      $('cameraOpenBtn').disabled = false;
      picker.removeAttribute('aria-busy');
      $('pickerOpen').disabled = !selectedPhoto;
    }
  }

  function setupUpload() {
    const dz = $('dropzone');
    const picker = $('photoPicker');
    dz.addEventListener('click', () => {
      if (!canPickPhoto() || picker.open) return;
      picker.showModal();
      refreshAlbum();
    });
    dz.addEventListener('keydown', event => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        dz.click();
      }
    });
    $('pickerClose').addEventListener('click', () => picker.close());
    $('pickerCancel').addEventListener('click', () => picker.close());
    $('pickerOpen').addEventListener('click', openSelectedPhoto);
    picker.addEventListener('click', event => {
      if (event.target !== picker) return;
      const r = picker.getBoundingClientRect();
      if (event.clientX < r.left || event.clientX > r.right || event.clientY < r.top || event.clientY > r.bottom) picker.close();
    });
    picker.addEventListener('close', resetAlbum);
    qsa('[data-source]').forEach(btn => btn.addEventListener('click', () => {
      refreshAlbum({ source: btn.dataset.source, folders: [] });
    }));
    $('albumUp').addEventListener('click', () => {
      refreshAlbum({ source: albumLocation.source, folders: albumLocation.folders.slice(0, -1) }, true);
    });
    $('albumToggle').addEventListener('click', () => {
      albumView = albumView === 'photos' ? 'folders' : 'photos';
      albumPage = 0;
      renderAlbum();
    });
    $('albumReload').addEventListener('click', () => {
      refreshAlbum(albumLocation, albumView === 'folders');
    });
    $('albumPrev').addEventListener('click', () => { albumPage--; renderAlbum(); });
    $('albumNext').addEventListener('click', () => { albumPage++; renderAlbum(); });
    document.addEventListener('paste', (event) => {
      if (!canPickPhoto()) return;
      const photo = Array.from(event.clipboardData?.files || []).find(file => file.type.startsWith('image/'));
      if (!photo) return uploadHint('upload.pasteHelp', true);
      event.preventDefault();
      pickPhoto(() => photo);
    });
    ['dragenter', 'dragover'].forEach((ev) => {
      dz.addEventListener(ev, (e) => {
        e.preventDefault(); e.stopPropagation();
        if (e.dataTransfer) e.dataTransfer.dropEffect = 'copy';
        dz.classList.add('hot');
      });
    });
    dz.addEventListener('dragleave', (e) => {
      e.preventDefault();
      if (!dz.contains(e.relatedTarget)) dz.classList.remove('hot');
    });
    dz.addEventListener('drop', (e) => {
      e.preventDefault(); e.stopPropagation();
      dz.classList.remove('hot');
      const file = e.dataTransfer?.files?.[0];
      if (file) pickPhoto(() => file);
    });
    ['dragover', 'drop'].forEach((ev) => {
      document.addEventListener(ev, (e) => {
        if (dz.contains(e.target)) return;
        e.preventDefault();
      });
    });
    $('removeBtn').addEventListener('click', (e) => { e.stopPropagation(); clearImage(); });
    $('retakeBtn').addEventListener('click', (e) => { e.stopPropagation(); openCamera(); });
    $('cameraOpenBtn').addEventListener('click', (e) => { e.preventDefault(); openCamera(); });
    $('toPortraitBtn').addEventListener('click', () => enterModeAndStyle('portrait'));
    $('toStyleBtn').addEventListener('click', () => enterModeAndStyle('image'));
    $('toVideoBtn')?.addEventListener('click', () => enterModeAndStyle('video'));
  }

  function faceReasonKey(reason) {
    const map = {
      ok: 'face.ok',
      noface: 'face.noface',
      side: 'face.side',
      tilt: 'face.tilt',
      pitch: 'face.pitch',
      small: 'face.small',
      error: 'face.error',
    };
    return map[reason] || 'face.noface';
  }

  function warmFaceGuard() {
    if (!window.FaceGuard || faceWarm) return faceWarm;
    faceWarm = window.FaceGuard.ready().catch(() => false);
    return faceWarm;
  }

  function setCameraFaceUi(assessed) {
    cameraFaceOk = !!(assessed && assessed.ok);
    const live = $('cameraFaceLive');
    const text = $('cameraFaceText');
    const btn = $('cameraCaptureBtn');
    if (!live || !text || !btn) return;
    const livePreview = !$('cameraVideo')?.classList.contains('hidden');
    if (!livePreview) {
      live.classList.add('hidden');
      return;
    }
    live.classList.remove('hidden');
    live.classList.toggle('ok', cameraFaceOk);
    live.classList.toggle('bad', !cameraFaceOk);
    text.textContent = t(cameraFaceOk ? 'face.liveOk' : (assessed?.reason === 'looking' ? 'face.looking' : 'face.liveBad'));
    if (!cameraFaceOk && assessed?.reason && assessed.reason !== 'ok' && assessed.reason !== 'looking') {
      if (['noface', 'side', 'tilt', 'pitch', 'small'].includes(assessed.reason)) {
        text.textContent = t(faceReasonKey(assessed.reason));
      }
    }
    btn.disabled = !cameraFaceOk;
  }

  async function handleFile(file, { skipFaceCheck = false, fromPicker = false } = {}) {
    const name = (file.name || '').toLowerCase();
    const looksImage = file.type ? /^image\/(jpeg|png|webp|gif)$/i.test(file.type) : /\.(jpe?g|png|webp|gif)$/i.test(name);
    if (!looksImage) return uploadHint('upload.invalid', true);
    if (file.size > 15 * 1024 * 1024) return uploadHint('upload.large', true);

    if (!skipFaceCheck && window.FaceGuard) {
      uploadHint('face.checking');
      try {
        await warmFaceGuard();
        const assessed = await window.FaceGuard.checkFile(file);
        if (fromPicker && !$('photoPicker').open) return;
        if (!assessed.ok) return uploadHint(faceReasonKey(assessed.reason), true);
      } catch (err) {
        console.warn(err);
        if (fromPicker && !$('photoPicker').open) return;
        return uploadHint('face.error', true);
      }
      uploadHint('face.uploadHint');
    }

    if (currentStage !== 'capture') return;
    imageFile = file;
    if (imageUrl) URL.revokeObjectURL(imageUrl);
    imageUrl = URL.createObjectURL(file);
    $('preview').src = imageUrl;
    updatePortraitEditor();
    if (!reducedTransitMotion.matches) {
      gsap.fromTo('#editor', { opacity: 0, y: 14 }, { opacity: 1, y: 0, duration: 0.45, ease: 'power3.out' });
    }
  }

  function clearImage() {
    imageFile = null;
    if (imageUrl) URL.revokeObjectURL(imageUrl);
    imageUrl = null;
    $('preview').removeAttribute('src');
    updatePortraitEditor();
    if (currentStage === 'capture') $('dropzone').focus({ preventScroll: true });
    uploadHint('face.uploadHint');
  }

  function setupCamera() {
    $('cameraCloseBtn').addEventListener('click', closeCamera);
    $('cameraModal').addEventListener('click', (e) => {
      if (e.target === $('cameraModal')) closeCamera();
    });
    $('cameraSwitchBtn').addEventListener('click', async () => {
      cameraFacing = cameraFacing === 'user' ? 'environment' : 'user';
      cameraBlob = null;
      $('cameraShot').classList.add('hidden');
      $('cameraVideo').classList.remove('hidden');
      $('cameraCaptureBtn').classList.remove('hidden');
      $('cameraCaptureBtn').disabled = true;
      $('cameraRetakeBtn').classList.add('hidden');
      $('cameraUseBtn').classList.add('hidden');
      await startCameraStream();
      startCameraFaceWatch();
    });
    $('cameraCaptureBtn').addEventListener('click', captureCameraFrame);
    $('cameraRetakeBtn').addEventListener('click', () => {
      cameraBlob = null;
      $('cameraShot').classList.add('hidden');
      $('cameraVideo').classList.remove('hidden');
      $('cameraCaptureBtn').classList.remove('hidden');
      $('cameraCaptureBtn').disabled = true;
      $('cameraRetakeBtn').classList.add('hidden');
      $('cameraUseBtn').classList.add('hidden');
      startCameraFaceWatch();
    });
    $('cameraUseBtn').addEventListener('click', () => {
      if (!cameraBlob) return;
      const file = new File([cameraBlob], `camera-${Date.now()}.jpg`, { type: 'image/jpeg' });
      closeCamera();
      handleFile(file, { skipFaceCheck: true });
    });
  }

  function startCameraFaceWatch() {
    if (!window.FaceGuard) {
      setCameraFaceUi({ ok: false, reason: 'error' });
      return;
    }
    cameraFaceOk = false;
    setCameraFaceUi({ ok: false, reason: 'looking' });
    window.FaceGuard.startVideo($('cameraVideo'), (assessed) => {
      if ($('cameraVideo')?.classList.contains('hidden')) return;
      setCameraFaceUi(assessed);
    });
  }

  async function openCamera() {
    if (!navigator.mediaDevices?.getUserMedia) {
      alert(t('camera.unsupported')); return;
    }
    const modal = $('cameraModal');
    modal.classList.add('open');
    modal.append($('pointerWave'));
    cameraBlob = null;
    cameraFaceOk = false;
    $('cameraShot').classList.add('hidden');
    $('cameraVideo').classList.remove('hidden');
    $('cameraCaptureBtn').classList.remove('hidden');
    $('cameraCaptureBtn').disabled = true;
    $('cameraRetakeBtn').classList.add('hidden');
    $('cameraUseBtn').classList.add('hidden');
    $('cameraStatus').textContent = t('camera.starting');
    $('cameraStatus').classList.remove('hidden');
    $('cameraFaceLive')?.classList.remove('hidden');
    try {
      warmFaceGuard();
      await startCameraStream();
      $('cameraStatus').classList.add('hidden');
      startCameraFaceWatch();
    } catch (err) {
      console.error(err);
      $('cameraStatus').textContent = t('camera.denied');
      window.FaceGuard?.stopVideo();
    }
  }

  async function startCameraStream() {
    stopCameraStream();
    cameraStream = await navigator.mediaDevices.getUserMedia({
      audio: false,
      video: { facingMode: { ideal: cameraFacing }, width: { ideal: 1280 }, height: { ideal: 960 } },
    });
    const video = $('cameraVideo');
    video.srcObject = cameraStream;
    await video.play();
    const mirror = cameraFacing === 'user';
    video.style.transform = mirror ? 'scaleX(-1)' : 'none';
  }

  function stopCameraStream() {
    window.FaceGuard?.stopVideo();
    if (cameraStream) {
      cameraStream.getTracks().forEach((tr) => tr.stop());
      cameraStream = null;
    }
    const video = $('cameraVideo');
    if (video) video.srcObject = null;
    cameraFaceOk = false;
  }

  function closeCamera() {
    stopCameraStream();
    cameraBlob = null;
    $('cameraModal').classList.remove('open');
    $('webgl').after($('pointerWave'));
  }

  function captureCameraFrame() {
    if (!cameraFaceOk) return;
    const video = $('cameraVideo');
    if (!video.videoWidth) return;
    window.FaceGuard?.stopVideo();
    const canvas = $('cameraCanvas');
    const w = video.videoWidth; const h = video.videoHeight;
    canvas.width = w; canvas.height = h;
    const ctx = canvas.getContext('2d');
    if (cameraFacing === 'user') { ctx.translate(w, 0); ctx.scale(-1, 1); }
    ctx.drawImage(video, 0, 0, w, h);
    canvas.toBlob((blob) => {
      if (!blob) return;
      cameraBlob = blob;
      const url = URL.createObjectURL(blob);
      const shot = $('cameraShot');
      shot.style.transform = 'none';
      shot.onload = () => URL.revokeObjectURL(url);
      shot.src = url;
      shot.classList.remove('hidden');
      video.classList.add('hidden');
      $('cameraFaceLive')?.classList.add('hidden');
      $('cameraCaptureBtn').classList.add('hidden');
      $('cameraRetakeBtn').classList.remove('hidden');
      $('cameraUseBtn').classList.remove('hidden');
    }, 'image/jpeg', 0.92);
  }

  function currentCatalog() {
    return mediaMode === 'video' ? VIDEO_TEMPLATES : STYLES;
  }

  function currentCategories() {
    return mediaMode === 'video' ? VIDEO_CATEGORIES : CATEGORIES;
  }

  function filteredItems() {
    return currentCatalog().filter((s) => activeCategory === 'all' || s.category === activeCategory);
  }

  function renderCategoryChips() {
    const wrap = $('categoryChips');
    if (!wrap) return;
    const cats = [{ key: 'all', name_zh: t('cat.all'), name_en: t('cat.all') }, ...currentCategories()];
    wrap.innerHTML = '';
    cats.forEach((c) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'cat' + (activeCategory === c.key ? ' on' : '');
      btn.setAttribute('aria-pressed', String(activeCategory === c.key));
      btn.textContent = LANG === 'zh' ? c.name_zh : c.name_en;
      btn.addEventListener('click', () => {
        activeCategory = c.key;
        updateDeckHeader();
        renderCategoryChips();
        wrap.querySelector('.on').focus({ preventScroll: true });
        renderStyles(true);
        const styleEl = $('stage-style');
        if (styleEl) styleEl.scrollTop = 0;
      });
      btn.addEventListener('mouseenter', () => document.body.classList.add('cursor-hover'));
      btn.addEventListener('mouseleave', () => document.body.classList.remove('cursor-hover'));
      wrap.appendChild(btn);
    });
  }

  function bindCardInteractivePhysics(card) {
    if (!matchMedia('(hover: hover) and (pointer: fine)').matches || reducedTransitMotion.matches) return;
    card.addEventListener('mouseenter', () => {
      document.body.classList.add('cursor-card');
    });
    card.addEventListener('mousemove', (e) => {
      const rect = card.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      const nx = (e.clientX - rect.left) / rect.width;
      const ny = (e.clientY - rect.top) / rect.height;
      card.style.setProperty('--mx', `${nx * 100}%`);
      card.style.setProperty('--my', `${ny * 100}%`);
      const cx = nx - 0.5;
      const cy = ny - 0.5;
      card.style.setProperty('--ry', `${(cx * 7).toFixed(2)}deg`);
      card.style.setProperty('--rx', `${(-cy * 6).toFixed(2)}deg`);
      card.style.setProperty('--px', `${(-cx * 12).toFixed(1)}px`);
      card.style.setProperty('--py', `${(-cy * 12).toFixed(1)}px`);
    });
    card.addEventListener('mouseleave', () => {
      document.body.classList.remove('cursor-card');
      card.style.setProperty('--rx', '0deg');
      card.style.setProperty('--ry', '0deg');
      card.style.setProperty('--px', '0px');
      card.style.setProperty('--py', '0px');
    });
  }

  function previewCoverUrl(src) {
    return src.replace(/\.(mp4|webm)(?=$|\?)/i, '.jpg');
  }

  function addTemplatePreview(cover, src) {
    const video = document.createElement('video');
    video.className = 'card-media';
    video.muted = true;
    video.loop = true;
    video.playsInline = true;
    video.preload = 'none';
    video.setAttribute('aria-hidden', 'true');

    // Leave the JPG underneath until a decoded frame is actually on screen.
    const showFrame = () => {
      if (!video.paused && video.readyState >= HTMLMediaElement.HAVE_CURRENT_DATA) {
        video.classList.add('has-frame');
      }
    };
    const showCover = () => video.classList.remove('has-frame');
    video.addEventListener('playing', () => {
      if (video.requestVideoFrameCallback) video.requestVideoFrameCallback(showFrame);
      else showFrame();
    });
    video.addEventListener('waiting', showCover);
    video.addEventListener('pause', showCover);
    video.addEventListener('error', () => video.remove(), { once: true });
    video.src = src;
    cover.after(video);
  }

  function stopTemplatePreviews() {
    if (!previewObserver) return;
    previewObserver.disconnect();
    previewObserver = null;
    qsa('#styleDeck video.card-media').forEach(video => video.pause());
  }

  function startTemplatePreviews() {
    if (previewObserver || !window.IntersectionObserver || mediaMode !== 'video' ||
        currentStage !== 'style' || document.hidden || $('stage-loading').classList.contains('active')) return;

    // Observe the stable card bounds, not the rotating face used by the flip animation.
    previewObserver = new IntersectionObserver((entries, observer) => {
      if (observer !== previewObserver) return;
      for (const { target, isIntersecting } of entries) {
        const video = target.querySelector('video.card-media');
        if (!video) continue;
        if (isIntersecting) video.play().catch(() => video.classList.remove('has-frame'));
        else video.pause();
      }
    }, { root: $('stage-style') });
    qsa('#styleDeck video.card-media').forEach(video => previewObserver.observe(video.closest('.card-stage')));
  }

  document.addEventListener('visibilitychange', () => {
    if (document.hidden) stopTemplatePreviews();
    else startTemplatePreviews();
  });

  function renderStyles(animate) {
    const deck = $('styleDeck');
    if (!deck) return;
    cardObserver?.disconnect();
    stopTemplatePreviews();
    deck.innerHTML = '';

    const isVideo = mediaMode === 'video';
    const list = filteredItems();
    const modelName = modelNameFor(mediaMode);
    $('styleCount').textContent = `${list.length} / ${currentCatalog().length} ${t('deck.works')}`;
    const pickText = t(isVideo ? 'videos.pick' : 'styles.pick');

    list.forEach((s, index) => {
      const card = document.createElement('article');
      card.className = 'poker'
        + (isVideo ? ' is-video' : s.category === 'portrait' ? ' is-portrait' : '')
        + (selectedStyle && selectedStyle.id === s.id ? ' selected' : '');
      card.dataset.styleId = s.id;
      card.tabIndex = 0;
      card.setAttribute('role', 'button');
      card.setAttribute('aria-label', `${s.name} - ${s.desc || ''}`);

      const category = (LANG === 'zh' ? s.category_zh : s.category_en) || s.category;
      const code = s.code || String(index + (isVideo ? 101 : 1)).padStart(3, '0');
      const number = isVideo ? `${code} · ${s.duration || 5}s` : `NO. ${code}`;
      const caption = isVideo ? `${category} · ${s.duration || 5} s` : category;
      const mediaSrc = s.preview || `/assets/previews/${isVideo ? 'templates' : 'styles'}/${s.id}.jpg`;
      const isVideoPreview = isVideo && /\.(mp4|webm)(?:$|\?)/i.test(mediaSrc);
      card.setAttribute('aria-label', `${s.name} · ${pickText}`);
      card.innerHTML = `
        <div class="card-stage"><div class="card-tilt"><div class="poker-inner">
          <div class="face face-back" aria-hidden="true">
            <svg viewBox="0 0 400 465" fill="none">
              <g stroke="rgba(255,255,255,.18)">
                <rect x="20" y="20" width="360" height="425" rx="14"/>
                <circle cx="200" cy="232" r="112" stroke-dasharray="3 6"/>
                <circle cx="200" cy="232" r="68"/>
                <path d="M200 70V395M56 232H344" opacity=".45"/>
              </g>
              <g font-family="Syne, sans-serif" font-weight="700" fill="#cdd4e6">
                <text x="42" y="52" font-size="11" letter-spacing="2.6" opacity=".5">${isVideo ? 'MOTION // TEMPLATE' : 'STYLE // ARCHIVE'}</text>
                <text x="200" y="246" font-size="42" text-anchor="middle" letter-spacing="2">${code}</text>
                <text x="42" y="422" font-size="10" letter-spacing="2" opacity=".38">AIGC EXPERIENCE</text>
              </g>
            </svg>
          </div>
          <div class="face face-front">
            <img class="card-media" alt="" loading="lazy" decoding="async">
            <div class="card-sheen"></div>
            <div class="card-hud"><span>${number}</span><span>${category}</span></div>
            <div class="card-veil"><p>${s.desc || ''}</p><span class="card-action">${pickText}${ARROW_DIAG_SVG}</span></div>
          </div>
        </div></div></div>
        <div class="card-caption">
          <span class="card-meta mono"></span>
          <h3 class="card-title"><span class="title-arrow" aria-hidden="true">→</span><span class="title-roller"><span>${s.name}</span><span aria-hidden="true">${s.name}</span></span></h3>
        </div>`;

      card.querySelector('.card-meta').textContent = s.category === 'portrait'
        ? s.desc : [caption, modelName, number].filter(Boolean).join(' · ');
      const cover = card.querySelector('img.card-media');
      cover.addEventListener('error', () => { cover.src = '/assets/previews/base.jpg'; }, { once: true });
      cover.src = previewCoverUrl(mediaSrc);
      if (isVideoPreview) addTemplatePreview(cover, mediaSrc);

      const trigger = (e) => {
        e.preventDefault();
        chooseAndGenerate(s);
      };
      card.addEventListener('click', trigger);
      card.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') trigger(e);
      });
      bindCardInteractivePhysics(card);
      deck.appendChild(card);
    });

    if (animate || currentStage === 'style') playCardEntrance();
    startTemplatePreviews();
  }

  function playCardEntrance() {
    cardObserver?.disconnect();
    if (reducedTransitMotion.matches || !window.IntersectionObserver) return;
    const cards = qsa('#styleDeck .poker');
    cardObserver = new IntersectionObserver((entries, observer) => {
      let order = 0;
      for (const entry of entries) {
        if (!entry.isIntersecting) continue;
        entry.target.style.setProperty('--flip-delay', `${0.85 + 0.13 * order++}s`);
        entry.target.classList.replace('waiting-to-flip', 'revealing');
        observer.unobserve(entry.target);
      }
    }, { root: $('stage-style'), threshold: 0.07 });
    for (const card of cards) {
      card.classList.remove('revealing');
      card.classList.add('waiting-to-flip');
      cardObserver.observe(card);
    }
  }

  async function chooseAndGenerate(s) {
    selectedStyle = s;
    qsa('#styleDeck .poker').forEach((el) => {
      el.classList.toggle('selected', el.dataset.styleId === s.id);
    });
    if (!imageFile) {
      alert(t('capture.sub'));
      goTo('capture');
      return;
    }
    try { await genOne(s); }
    catch (e) { alert('生成失败 / Generation failed: ' + e.message); }
  }

  /* ---------- Generate / loading / result ---------- */
  function buildForm(item, isVideo) {
    const fd = new FormData();
    fd.append('image', imageFile);
    fd.append(isVideo ? 'template_id' : 'style_id', item.id);
    fd.append('subject', DEFAULT_SUBJECT);
    const local = !isVideo && serverHealth.image_mode === 'qwen_local';
    const prompt = (local && localImagePrompts[item.id]) || item.prompt || '';
    fd.append('prompt', prompt.replaceAll('{subject}', DEFAULT_SUBJECT));
    return fd;
  }

  const portraitStudio = window.frameElement?.id === 'portraitStudio';
  const transitFilms = portraitStudio ? {
    forward: ['/assets/portrait/forward.webm', '/assets/portrait/forward.jpg'],
    return: ['/assets/portrait/return.webm', '/assets/portrait/return.jpg'],
    wait: ['/assets/portrait/wait.webm', '/assets/portrait/wait.jpg'],
  } : {
    forward: ['/assets/space-forward-hd.mp4?v=spaceOnly', '/assets/space-hd-poster.jpg?v=spaceOnly'],
    return: ['/assets/space-return-hd.mp4?v=spaceOnly', '/assets/space-return-poster.jpg?v=spaceOnly'],
    wait: ['/assets/space-wait.mp4', '/assets/space-wait-poster.jpg'],
  };

  function startWaitScene() {
    const film = $('waitingFilm');
    film.poster = transitFilms.wait[1];
    film.hidden = reducedTransitMotion.matches;
    if (film.hidden) return;
    if (!film.hasAttribute('src')) film.src = transitFilms.wait[0];
    film.currentTime = 0;
    film.play().catch(() => { if (film.paused) film.hidden = true; });
  }

  function setWaitProgress(value) {
    const count = $('loadCount');
    count.textContent = String(value).padStart(2, '0');
    count.setAttribute('aria-valuenow', String(value));
    $('genProgressBar').style.width = value + '%';
  }

  function playTransit(direction, { status = '', playbackRate = 1, maxMs = 0 } = {}) {
    const [source, poster] = transitFilms[direction];
    const overlay = $('stage-loading');
    const video = $('generationTransit');
    const skip = $('skipTransit');
    video.poster = poster;
    stopTemplatePreviews();
    qs('.app').inert = true;
    overlay.classList.add('active');
    overlay.setAttribute('aria-hidden', 'false');
    $('genOverlayTitle').textContent = status;
    video.hidden = reducedTransitMotion.matches;
    skip.hidden = video.hidden;
    if (video.hidden) return Promise.resolve();
    video.defaultPlaybackRate = playbackRate;
    video.src = source;
    video.playbackRate = playbackRate;
    return new Promise((resolve) => {
      // Give a stalled player a way out without limiting a healthy clip's duration.
      let timeout;
      let finished = false;
      function resetStallTimer() {
        clearTimeout(timeout);
        timeout = setTimeout(finish, 14000);
      }
      function finish() {
        if (finished) return;
        finished = true;
        clearTimeout(timeout);
        video.removeEventListener('timeupdate', resetStallTimer);
        video.pause();
        skip.hidden = true;
        skip.removeEventListener('click', finish);
        video.removeEventListener('ended', finish);
        video.removeEventListener('error', finish);
        overlay.removeEventListener('transitclose', finish);
        resolve();
      }
      skip.addEventListener('click', finish);
      video.addEventListener('ended', finish);
      video.addEventListener('timeupdate', resetStallTimer);
      video.addEventListener('error', finish);
      overlay.addEventListener('transitclose', finish);
      skip.focus({ preventScroll: true });
      resetStallTimer();
      if (maxMs > 0) setTimeout(finish, maxMs);
      video.play().catch(finish);
    });
  }

  async function returnToCatalog() {
    if (currentStage !== 'result' || $('stage-loading').classList.contains('active')) return;
    stopTicketPoll();
    pauseResultVideo();
    if (!reducedTransitMotion.matches) await playTransit('return', { playbackRate: 1.25 });
    goTo('style', { animate: false });
    if ($('stage-loading').classList.contains('active')) await hideLoading();
    $('stage-style').focus({ preventScroll: true });
  }

  function hideLoading() {
    const overlay = $('stage-loading');
    overlay.dispatchEvent(new Event('transitclose'));
    return new Promise((resolve) => {
      gsap.to(overlay, {
        opacity: 0, duration: 0.28, ease: 'power2.out',
        onComplete: () => {
          $('generationTransit').pause();
          overlay.classList.remove('active', 'waiting');
          if (overlay.contains($('pointerWave'))) $('webgl').after($('pointerWave'));
          $('waitingFilm').pause();
          document.body.classList.remove('cursor-hover');
          overlay.setAttribute('aria-hidden', 'true');
          gsap.set(overlay, { clearProps: 'opacity' });
          qs('.app').inert = false;
          startTemplatePreviews();
          resolve();
        },
      });
    });
  }

  function fillResult(data, { reloadMedia = true } = {}) {
    lastResultData = data;
    const isVideo = data.media_type === 'video';
    const ready = data.status === 'ready';
    const failed = data.status === 'failed';
    const pending = !ready && !failed;
    const item = (isVideo ? VIDEO_TEMPLATES : STYLES).find(s => s.id === data.style_id) || selectedStyle;
    const itemName = item?.name || data.style_name || data.style_id || '';
    const code = data.code || '';

    $('stage-result').dataset.status = data.status;
    const titleKey = isVideo ? 'result.pendingVideo' : 'result.pendingImage';
    $('resultTitle').textContent = t(ready ? 'result.title' : failed ? 'result.failedTitle' : titleKey);
    $('resultSub').textContent = t(ready ? 'result.sub' : failed ? 'result.failed' : 'result.pending');
    if (pending && isVideo && serverHealth.video_mode === 'wan_local') {
      $('resultSub').textContent = LANG === 'zh' ? '本机生成需要几分钟，记下取件码即可离开。'
        : 'Local generation takes several minutes. Save your pickup code before leaving.';
    }
    $('resultCode').textContent = code;
    $('resultProgress').hidden = !pending;
    $('resultMediaWrap').classList.toggle('hidden', !ready);
    $('downloadBtn').hidden = !ready;

    $('resultMeta').textContent = itemName;
    if (pending) {
      const cover = $('resultCover');
      cover.onerror = () => {
        cover.onerror = null;
        cover.src = '/assets/previews/base.jpg';
      };
      cover.src = previewCoverUrl(item?.preview || '/assets/previews/base.jpg');
    }
    if (!ready) return;

    const url = data.media_url || data.video_url || data.image_url;
    const dl = $('downloadBtn');
    $('downloadLabel').textContent = t(isVideo ? 'result.downloadVideo' : 'result.download');
    dl.href = url;
    dl.download = (code || 'result') + (isVideo ? '.mp4' : '.jpg');
    const img = $('resultImage');
    const video = $('resultVideo');
    img.alt = itemName;
    video.setAttribute('aria-label', itemName);
    if (!reloadMedia) return;
    img.classList.toggle('hidden', isVideo);
    video.classList.toggle('hidden', !isVideo);
    const media = isVideo ? video : img;
    media.src = url;
    if (isVideo) video.play().catch(() => {});
  }

  async function readGeneration(response, onStage, onTicket) {
    if (!response.headers.get('content-type')?.includes('application/x-ndjson')) return response.json();
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    try {
      while (true) {
        const { value, done } = await reader.read();
        buffer += decoder.decode(value, { stream: !done });
        const lines = buffer.split('\n');
        buffer = lines.pop();
        for (const line of lines) {
          if (!line.trim()) continue;
          const event = JSON.parse(line);
          if (event.ticket && onTicket) await onTicket(event.ticket);
          if (event.error) throw new Error(event.error);
          if (event.result) return event.result;
          if (event.stage) onStage(event.stage);
        }
        if (done) return null;
      }
    } finally {
      reader.releaseLock();
    }
  }

  let submitting = false;
  let ticketWatch;

  function stopTicketPoll() {
    if (!ticketWatch) return;
    clearInterval(ticketWatch.clock);
    clearTimeout(ticketWatch.poll);
    ticketWatch.controller.abort();
    ticketWatch = null;
  }

  function watchTicket(ticket, started) {
    stopTicketPoll();
    const watch = { controller: new AbortController() };
    ticketWatch = watch;
    const tick = () => {
      const elapsed = Math.floor((performance.now() - started) / 1000);
      const pad = n => String(n).padStart(2, '0');
      $('resultElapsed').textContent = pad(Math.floor(elapsed / 60)) + ':' + pad(elapsed % 60);
    };
    tick();
    watch.clock = setInterval(tick, 1000);

    // The API reports a state, not a percentage. Poll independently of the elapsed clock.
    async function poll() {
      try {
        const res = await fetch('/api/photos/' + encodeURIComponent(ticket.code), {
          signal: watch.controller.signal, cache: 'no-store',
        });
        if (res.ok) {
          const data = await res.json();
          if (ticketWatch !== watch) return;
          if (data.status === 'ready' || data.status === 'failed') {
            stopTicketPoll();
            fillResult(data);
            return;
          }
        }
      } catch (err) {
        if (err.name !== 'AbortError') console.warn(err);
      }
      if (ticketWatch === watch) watch.poll = setTimeout(poll, 3000);
    }
    poll();
  }

  async function genOne(item) {
    const isVideo = mediaMode === 'video';
    const endpoint = isVideo ? '/api/transform-video' : '/api/transform';
    if (submitting || $('stage-loading').classList.contains('active')) return;
    submitting = true;
    const started = performance.now();
    let released = false;
    const transit = playTransit('forward', {
      playbackRate: 2.8,
      maxMs: 3200,
      status: t('load.quick'),
    });
    try {
      const res = await fetch(endpoint, {
        method: 'POST',
        headers: { Accept: 'application/x-ndjson' },
        body: buildForm(item, isVideo),
      });
      if (!res.ok) {
        const e = await res.json().catch(() => ({}));
        throw new Error(e.detail || res.statusText);
      }
      await readGeneration(res, () => {}, async (ticket) => {
        await transit;
        released = true;
        submitting = false;
        await hideLoading();
        fillResult(ticket);
        window.__hasGeneratedResult = true;
        goTo('result', { animate: false });
        if (ticket.status === 'pending') watchTicket(ticket, started);
        $('stage-result').focus({ preventScroll: true });
      });
    } catch (err) {
      if (released) return;
      submitting = false;
      await transit;
      await hideLoading();
      alert('生成失败 / Generation failed: ' + err.message);
    }
  }

  function setupResultActions() {
    const copyButton = $('copyCodeBtn');
    let resetLabel;
    copyButton.addEventListener('click', async () => {
      const codeElement = $('resultCode');
      const code = codeElement.textContent.trim();
      if (!code) return;
      let copied = false;
      try {
        await navigator.clipboard.writeText(code);
        copied = true;
      } catch {
        const range = document.createRange();
        range.selectNodeContents(codeElement);
        const selection = window.getSelection();
        selection.removeAllRanges();
        selection.addRange(range);
        try { copied = document.execCommand('copy'); } catch { /* Leave the code selected for manual copy. */ }
        if (copied) selection.removeAllRanges();
      }
      clearTimeout(resetLabel);
      $('copyCodeLabel').textContent = t(copied ? 'result.copied' : 'result.copyManually');
      resetLabel = setTimeout(() => { $('copyCodeLabel').textContent = t('result.copy'); }, copied ? 2000 : 5000);
    });
    $('againBtn').addEventListener('click', returnToCatalog);
    $('homeBtn').addEventListener('click', () => {
      selectedStyle = null;
      clearImage();
      goTo('home');
    });
  }

  /* ---------- Init ---------- */
  async function init() {
    initLusionButtons();
    setupCursor();
    window.__webgl = setupWebGL();

    await applyLang({ reloadCatalogs: false });
    qsa('.js-split').forEach((el) => {
      if (!el.closest('#stage-home')) splitText(el);
    });
    setupMagnetic();
    setupUpload();
    setupCamera();
    setupResultActions();
    setupWheelNav();
    warmFaceGuard();

    $('langZh').addEventListener('click', () => {
      localStorage.setItem('aigc_experience_lang', 'zh');
      applyLang({ reloadCatalogs: true });
    });
    $('langEn').addEventListener('click', () => {
      localStorage.setItem('aigc_experience_lang', 'en');
      applyLang({ reloadCatalogs: true });
    });
    $('startBtn').addEventListener('click', () => goTo('capture'));
    $('brandHome').addEventListener('click', (e) => { e.preventDefault(); goTo('home'); });
    qsa('[data-back]').forEach((btn) => {
      btn.addEventListener('click', () => {
        goTo(btn.dataset.back, { fromBackButton: true });
      });
    });

    qsa('.js-pickup-link, a[href="/pickup"], a[href="/pickup.html"]').forEach((a) => {
      a.addEventListener('click', () => markPreloaderSeen());
    });
    applyPickupLinks();

    const fromPickup = /pickup/i.test(document.referrer || '');
    const skipPreloader = hasSeenPreloader()
      || document.documentElement.classList.contains('skip-preloader')
      || fromPickup;
    if (skipPreloader) markPreloaderSeen();

    const bootTasks = [
      fetchCatalogs(LANG),
      fetch('/api/health').then((r) => r.json()).then(async (h) => {
        serverHealth = {
          image_mode: h.image_mode || h.mode || 'demo',
          video_mode: h.video_mode || h.mode || 'demo',
          model: h.model || '',
          video_model: h.video_model || '',
          pickup_url: h.pickup_url || serverHealth.pickup_url,
        };
        applyPickupLinks();
        if (serverHealth.image_mode === 'qwen_local') {
          // A running server may still have an older catalog. Fall back to it if offline.
          const response = await fetch('/assets/qwen-prompts.json', { cache: 'no-cache' });
          if (response.ok) localImagePrompts = await response.json();
        }
      }).catch(() => {}),
    ];
    if (!skipPreloader) bootTasks.unshift(runPreloader());
    await Promise.all(bootTasks);

    updateDeckHeader();
    renderCategoryChips();
    renderStyles(false);
    updateModeBadge();
    syncRail(false);
    window.addEventListener('resize', () => syncRail(false));

    markPreloaderSeen();
    await revealApp({ skipPreloader });
    setupHeroBrandFlip();
  }

  window.addEventListener('DOMContentLoaded', init);
})();
