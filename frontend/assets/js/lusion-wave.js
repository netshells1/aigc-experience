/* Lusion-inspired 2D Navier-Stokes fluid + geometric particle wave sea (transparent overlay) */
(() => {
  /**
   * Lightweight 2D Stable Fluids (Eulerian grid) solver with vorticity confinement.
   * Produces coherent swirling wakes, curling crests, and fast splash plumes.
   */
  class FluidField2D {
    constructor(nx, ny) {
      this.resize(nx, ny);
    }

    resize(nx, ny) {
      this.nx = Math.max(32, nx | 0);
      this.ny = Math.max(24, ny | 0);
      const n = this.nx * this.ny;
      this.u = new Float32Array(n);
      this.v = new Float32Array(n);
      this.u0 = new Float32Array(n);
      this.v0 = new Float32Array(n);
      this.p = new Float32Array(n);
      this.div = new Float32Array(n);
      this.curl = new Float32Array(n);
    }

    idx(i, j) {
      return j * this.nx + i;
    }

    addImpulse(nxPos, nyPos, fx, fy, radiusNorm) {
      const { nx, ny, u, v } = this;
      const cx = nxPos * (nx - 1);
      const cy = nyPos * (ny - 1);
      const rx = Math.max(2.0, radiusNorm * nx);
      const ry = Math.max(2.0, radiusNorm * nx); // isotropic in world pixels since nx/ny matches aspect
      const r2 = rx * rx;

      const x0 = Math.max(1, Math.floor(cx - rx * 1.6));
      const x1 = Math.min(nx - 2, Math.ceil(cx + rx * 1.6));
      const y0 = Math.max(1, Math.floor(cy - ry * 1.6));
      const y1 = Math.min(ny - 2, Math.ceil(cy + ry * 1.6));

      for (let j = y0; j <= y1; j++) {
        const dy = j - cy;
        const dy2 = dy * dy;
        const row = j * nx;
        for (let i = x0; i <= x1; i++) {
          const dx = i - cx;
          const d2 = dx * dx + dy2;
          if (d2 > r2 * 2.5) continue;
          const w = Math.exp(-d2 / (r2 * 0.55));
          const k = row + i;
          u[k] += fx * w;
          v[k] += fy * w;
        }
      }
    }

    step(dt) {
      const { nx, ny } = this;
      // 1. Vorticity confinement keeps wave tips & curls crisp and energetic
      this.applyVorticity(dt, 16.0);

      // 2. Semi-Lagrangian self-advection of velocity
      this.advect(this.u0, this.u, this.u, this.v, dt);
      this.advect(this.v0, this.v, this.u, this.v, dt);

      // Swap buffers
      let tmp = this.u; this.u = this.u0; this.u0 = tmp;
      tmp = this.v; this.v = this.v0; this.v0 = tmp;

      // 3. Time-normalized viscous decay (snappy settle)
      const decay = Math.pow(0.94, dt * 60);
      const n = nx * ny;
      for (let k = 0; k < n; k++) {
        this.u[k] *= decay;
        this.v[k] *= decay;
      }

      // 4. Divergence-free pressure projection
      this.project(12);
    }

    applyVorticity(dt, strength) {
      const { nx, ny, u, v, curl } = this;
      for (let j = 1; j < ny - 1; j++) {
        const row = j * nx;
        for (let i = 1; i < nx - 1; i++) {
          const k = row + i;
          const dvdx = v[k + 1] - v[k - 1];
          const dudy = u[k + nx] - u[k - nx];
          curl[k] = 0.5 * (dvdx - dudy);
        }
      }

      for (let j = 2; j < ny - 2; j++) {
        const row = j * nx;
        for (let i = 2; i < nx - 2; i++) {
          const k = row + i;
          const dwDx = 0.5 * (Math.abs(curl[k + 1]) - Math.abs(curl[k - 1]));
          const dwDy = 0.5 * (Math.abs(curl[k + nx]) - Math.abs(curl[k - nx]));
          const len = Math.hypot(dwDx, dwDy) + 1e-5;
          const Nx = dwDx / len;
          const Ny = dwDy / len;
          const w = curl[k];
          u[k] += (Ny * w) * strength * dt;
          v[k] += (-Nx * w) * strength * dt;
        }
      }
    }

    advect(dst, src, velU, velV, dt) {
      const { nx, ny } = this;
      const scaleX = nx * 1.35;
      const scaleY = ny * 1.35;
      const maxX = nx - 1.001;
      const maxY = ny - 1.001;

      for (let j = 1; j < ny - 1; j++) {
        const row = j * nx;
        for (let i = 1; i < nx - 1; i++) {
          const k = row + i;
          let x = i - velU[k] * scaleX * dt;
          let y = j - velV[k] * scaleY * dt;
          if (x < 0.5) x = 0.5;
          else if (x > maxX) x = maxX;
          if (y < 0.5) y = 0.5;
          else if (y > maxY) y = maxY;

          const i0 = x | 0;
          const j0 = y | 0;
          const i1 = i0 + 1;
          const j1 = j0 + 1;
          const sx = x - i0;
          const sy = y - j0;
          const s0 = 1 - sx;
          const t0 = 1 - sy;

          const k00 = j0 * nx + i0;
          const k10 = k00 + 1;
          const k01 = k00 + nx;
          const k11 = k01 + 1;

          dst[k] = t0 * (s0 * src[k00] + sx * src[k10]) +
                   sy * (s0 * src[k01] + sx * src[k11]);
        }
      }
      this.setBoundary(dst);
    }

    project(iters) {
      const { nx, ny, u, v, p, div } = this;
      for (let j = 1; j < ny - 1; j++) {
        const row = j * nx;
        for (let i = 1; i < nx - 1; i++) {
          const k = row + i;
          div[k] = -0.5 * ((u[k + 1] - u[k - 1]) + (v[k + nx] - v[k - nx]));
          p[k] = 0;
        }
      }
      this.setBoundary(div);
      this.setBoundary(p);

      for (let iter = 0; iter < iters; iter++) {
        for (let j = 1; j < ny - 1; j++) {
          const row = j * nx;
          for (let i = 1; i < nx - 1; i++) {
            const k = row + i;
            p[k] = (div[k] + p[k - 1] + p[k + 1] + p[k - nx] + p[k + nx]) * 0.25;
          }
        }
        this.setBoundary(p);
      }

      for (let j = 1; j < ny - 1; j++) {
        const row = j * nx;
        for (let i = 1; i < nx - 1; i++) {
          const k = row + i;
          u[k] -= 0.5 * (p[k + 1] - p[k - 1]);
          v[k] -= 0.5 * (p[k + nx] - p[k - nx]);
        }
      }
      this.setBoundaryVel(u, v);
    }

    setBoundary(f) {
      const { nx, ny } = this;
      for (let i = 1; i < nx - 1; i++) {
        f[i] = f[nx + i];
        f[(ny - 1) * nx + i] = f[(ny - 2) * nx + i];
      }
      for (let j = 1; j < ny - 1; j++) {
        f[j * nx] = f[j * nx + 1];
        f[j * nx + nx - 1] = f[j * nx + nx - 2];
      }
    }

    setBoundaryVel(u, v) {
      const { nx, ny } = this;
      for (let i = 1; i < nx - 1; i++) {
        u[i] = u[nx + i];
        v[i] = -v[nx + i] * 0.3;
        u[(ny - 1) * nx + i] = u[(ny - 2) * nx + i];
        v[(ny - 1) * nx + i] = -v[(ny - 2) * nx + i] * 0.5;
      }
      for (let j = 1; j < ny - 1; j++) {
        u[j * nx] = -u[j * nx + 1] * 0.3;
        v[j * nx] = v[j * nx + 1];
        u[j * nx + nx - 1] = -u[j * nx + nx - 2] * 0.3;
        v[j * nx + nx - 1] = v[j * nx + nx - 2];
      }
    }

    sample(nxPos, nyPos) {
      const { nx, ny, u, v, curl } = this;
      const x = Math.max(0.5, Math.min(nx - 1.501, nxPos * (nx - 1)));
      const y = Math.max(0.5, Math.min(ny - 1.501, nyPos * (ny - 1)));
      const i0 = x | 0;
      const j0 = y | 0;
      const sx = x - i0;
      const sy = y - j0;
      const s0 = 1 - sx;
      const t0 = 1 - sy;

      const k00 = j0 * nx + i0;
      const k10 = k00 + 1;
      const k01 = k00 + nx;
      const k11 = k01 + 1;

      const fx = t0 * (s0 * u[k00] + sx * u[k10]) + sy * (s0 * u[k01] + sx * u[k11]);
      const fy = t0 * (s0 * v[k00] + sx * v[k10]) + sy * (s0 * v[k01] + sx * v[k11]);
      const w = t0 * (s0 * curl[k00] + sx * curl[k10]) + sy * (s0 * curl[k01] + sx * curl[k11]);
      return { fx, fy, w };
    }
  }

  /**
   * Main Lusion Wave Background Controller.
   * Renders a transparent field of geometric particles over the page.
   */
  class LusionWaveEngine {
    static pourCapacity = 300;

    constructor(canvas) {
      this.canvas = canvas;
      this.active = false;
      this.rafId = null;
      this.width = 1;
      this.height = 1;
      this.dpr = 1;
      this.time = 0;
      this.lastTs = 0;

      this.pointer = {
        prevX: 0, prevY: 0,
        hasPrev: false,
      };

      this.fluid = new FluidField2D(112, 64);
      this.particles = null;
      this.count = 0;
      this.pour = null;
      this.fallingParticles = [];

      this.initGL();
      if (!this.renderer) return;
      this.resize();
      this.bindEvents();
    }

    initGL() {
      const THREE = window.THREE;
      if (!THREE || !this.canvas) return;

      try {
        this.renderer = new THREE.WebGLRenderer({ canvas: this.canvas, alpha: true });
      } catch (_) {
        return;
      }
      this.renderer.setClearColor(0x000000, 0);

      this.scene = new THREE.Scene();
      this.camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 10);
      this.camera.position.z = 1;

    }

    buildParticleMesh() {
      const THREE = window.THREE;
      if (!this.scene) return;

      if (this.particleMesh) {
        this.scene.remove(this.particleMesh);
        this.particleMesh.geometry.dispose();
        this.particleMat.dispose();
      }

      const baseQuad = new THREE.PlaneGeometry(1, 1);
      const instGeo = new THREE.InstancedBufferGeometry();
      instGeo.index = baseQuad.index;
      instGeo.attributes.position = baseQuad.attributes.position;
      instGeo.attributes.uv = baseQuad.attributes.uv;

      const maxCount = this.count + LusionWaveEngine.pourCapacity;
      this.aCenter = new Float32Array(maxCount * 2);
      this.aAngle = new Float32Array(maxCount);
      this.aSize = new Float32Array(maxCount);
      this.aShape = new Float32Array(maxCount);
      this.aAlpha = new Float32Array(maxCount);

      this.attrCenter = new THREE.InstancedBufferAttribute(this.aCenter, 2);
      this.attrCenter.setUsage(THREE.DynamicDrawUsage);
      this.attrAngle = new THREE.InstancedBufferAttribute(this.aAngle, 1);
      this.attrAngle.setUsage(THREE.DynamicDrawUsage);
      this.attrSize = new THREE.InstancedBufferAttribute(this.aSize, 1);
      this.attrSize.setUsage(THREE.DynamicDrawUsage);
      this.attrAlpha = new THREE.InstancedBufferAttribute(this.aAlpha, 1);
      this.attrAlpha.setUsage(THREE.DynamicDrawUsage);
      this.attrShape = new THREE.InstancedBufferAttribute(this.aShape, 1);
      this.attrShape.setUsage(THREE.DynamicDrawUsage);

      instGeo.setAttribute('aCenter', this.attrCenter);
      instGeo.setAttribute('aAngle', this.attrAngle);
      instGeo.setAttribute('aSize', this.attrSize);
      instGeo.setAttribute('aShape', this.attrShape);
      instGeo.setAttribute('aAlpha', this.attrAlpha);
      instGeo.instanceCount = this.count;

      this.particleMat = new THREE.ShaderMaterial({
        uniforms: {
          uResolution: { value: new THREE.Vector2(this.width, this.height) },
          uDpr: { value: this.dpr || 1 },
        },
        vertexShader: /* glsl */ `
          uniform vec2 uResolution;
          attribute vec2 aCenter;
          attribute float aAngle;
          attribute float aSize;
          attribute float aShape;
          attribute float aAlpha;

          varying vec2 vLocal;
          varying float vShape;
          varying float vSize;
          varying float vAlpha;

          void main() {
            vLocal = uv - 0.5;
            vShape = aShape;
            vSize = aSize;
            vAlpha = aAlpha;

            float c = cos(aAngle);
            float s = sin(aAngle);
            vec2 rotated = mat2(c, -s, s, c) * (position.xy * aSize);
            vec2 pxPos = aCenter + rotated;

            // Convert CSS pixel space (top-left origin) -> NDC
            vec2 ndc = vec2(
              (pxPos.x / uResolution.x) * 2.0 - 1.0,
              1.0 - (pxPos.y / uResolution.y) * 2.0
            );
            gl_Position = vec4(ndc, 0.0, 1.0);
          }
        `,
        fragmentShader: /* glsl */ `
          uniform float uDpr;
          varying vec2 vLocal;
          varying float vShape;
          varying float vSize;
          varying float vAlpha;

          float sdBox(vec2 p, vec2 b) {
            vec2 d = abs(p) - b;
            return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0);
          }

          float sdEqTri(vec2 p, float r) {
            const float k = 1.73205080757;
            p.x = abs(p.x) - r;
            p.y = p.y + r / k;
            if (p.x + k * p.y > 0.0) p = vec2(p.x - k * p.y, -k * p.x - p.y) * 0.5;
            p.x -= clamp(p.x, -2.0 * r, 0.0);
            return -length(p) * sign(p.y);
          }

          void main() {
            vec2 p = vLocal;
            float d = 1.0;

            if (vShape < 0.5) {
              // 0: Crisp 4-arm cross (+ / x)
              d = min(sdBox(p, vec2(0.42, 0.125)), sdBox(p, vec2(0.125, 0.42)));
            } else if (vShape < 1.5) {
              // 1: Filled square / diamond
              d = sdBox(p, vec2(0.28, 0.28));
            } else if (vShape < 2.5) {
              // 2: Filled circle / dot
              d = length(p) - 0.30;
            } else {
              // 3: Filled triangle
              d = sdEqTri(vec2(p.x, -p.y + 0.03), 0.36);
            }

            float aa = 0.62 / max(vSize * uDpr, 6.0);
            float mask = 1.0 - smoothstep(-aa, aa, d);
            if (mask < 0.01) discard;
            gl_FragColor = vec4(1.0, 1.0, 1.0, mask * vAlpha);
          }
        `,
        transparent: true,
        side: THREE.DoubleSide,
        depthTest: false,
        depthWrite: false,
      });

      this.particleMesh = new THREE.Mesh(instGeo, this.particleMat);
      this.particleMesh.frustumCulled = false;
      this.particleMesh.renderOrder = 1;
      this.scene.add(this.particleMesh);
    }

    crestY(nx, t) {
      const H = this.height;
      const base = H * 0.635;
      const w1 = Math.sin(nx * 5.0 + t * 1.15) * (H * 0.036);
      const w2 = Math.sin(nx * 9.4 - t * 1.65 + 1.3) * (H * 0.017);
      const w3 = Math.cos(nx * 2.6 + t * 0.72) * (H * 0.022);
      return base + w1 + w2 + w3;
    }

    generateParticles() {
      const W = this.width;
      const H = this.height;
      const seaHeight = H * 0.43;

      // Adaptive spacing targeting ~2,400 - 3,200 crisp particles on desktop
      const targetCount = Math.min(3200, Math.max(1000, Math.round((W * seaHeight) / 170)));
      const spacing = Math.max(11.0, Math.min(16.5, Math.sqrt((W * seaHeight) / targetCount)));

      const cols = Math.ceil((W + spacing * 2) / spacing);
      const rows = Math.ceil((seaHeight + spacing * 2) / spacing);

      const list = [];
      const baseSize = Math.max(8.5, Math.min(11.8, W * 0.0078));

      for (let r = 0; r < rows; r++) {
        for (let c = 0; c < cols; c++) {
          // Slight natural thinning right at the top crest edge for organic spray look
          if (r === 0 && Math.random() < 0.35) continue;
          if (r === 1 && Math.random() < 0.14) continue;

          const jitterX = (Math.random() - 0.5) * spacing * 0.78;
          const jitterY = (Math.random() - 0.5) * spacing * 0.74;
          const baseX = (c - 0.5) * spacing + (r % 2 ? spacing * 0.5 : 0) + jitterX;
          const depth = r * spacing + jitterY;

          // Subtle diagonal/wavy shape banding like Lusion's confetti sea
          const band = ((c * 0.62 + r * 0.88 + Math.sin(c * 0.24 + r * 0.15) * 1.15) % 4 + 4) % 4;
          const shape = Math.random() < 0.2 ? Math.floor(Math.random() * 4) : Math.floor(band);

          const hx = baseX;
          const hy = this.crestY(baseX / W, 0) + depth;
          const sizeScale = shape === 0 ? 1.12 : shape === 2 ? 0.88 : 1.0;

          list.push({
            baseX,
            depth,
            x: hx,
            y: hy,
            vx: 0,
            vy: 0,
            angle: Math.random() * Math.PI * 2,
            angVel: 0,
            spinDir: Math.random() > 0.5 ? 1 : -1,
            phase: Math.random() * Math.PI * 2,
            shape,
            size: baseSize * sizeScale * (0.86 + Math.random() * 0.28),
            alpha: r === 0 ? 0.88 + Math.random() * 0.12 : 0.94 + Math.random() * 0.06,
          });
        }
      }

      this.particles = list;
      this.count = list.length;
      this.buildParticleMesh();

      for (let i = 0; i < this.count; i++) {
        const p = list[i];
        this.aShape[i] = p.shape;
        this.aSize[i] = p.size;
        this.aAlpha[i] = p.alpha;
      }
      this.attrShape.needsUpdate = true;
      this.attrSize.needsUpdate = true;
      this.attrAlpha.needsUpdate = true;
    }

    resize() {
      const rect = this.canvas.getBoundingClientRect();
      this.width = Math.max(1, Math.round(rect.width || window.innerWidth));
      this.height = Math.max(1, Math.round(rect.height || window.innerHeight));
      this.dpr = Math.min(window.devicePixelRatio || 1, 2);
      this.renderer.setPixelRatio(this.dpr);
      this.renderer.setSize(this.width, this.height, false);

      const cellSize = Math.max(this.width, this.height) / 112;
      const nx = Math.max(32, Math.round(this.width / cellSize));
      const ny = Math.max(24, Math.round(this.height / cellSize));
      if (this.fluid.nx !== nx || this.fluid.ny !== ny) {
        this.fluid.resize(nx, ny);
      }
      this.pointer.hasPrev = false;
      this.pour = null;
      this.fallingParticles.length = 0;
      this.generateParticles();
    }

    injectScreenImpulse(x, y, dx, dy) {
      if (!this.active) return;
      const nx = x / this.width;
      const ny = y / this.height;
      if (nx < -0.05 || nx > 1.05 || ny < -0.05 || ny > 1.05) return;

      const scale = 1.0 / Math.max(this.width, 600);
      let fx = dx * scale * 4.2;
      let fy = dy * scale * 4.2;

      // Wave-lift physics: horizontal sweeps through or near the sea curl upward like breaking spray
      const crest = this.crestY(nx, this.time) / this.height;
      const aboveCrest = Math.max(0, crest - ny);
      const response = Math.max(0.38, 1 - aboveCrest * 0.9);
      fx *= response;
      fy = (fy - Math.abs(fx) * 0.68) * response;

      const maxF = 0.17;
      const mag = Math.hypot(fx, fy);
      if (mag > maxF) {
        const s = maxF / mag;
        fx *= s;
        fy *= s;
      }

      // Let movement over the page heading reach the crest below the pointer.
      this.fluid.addImpulse(nx, Math.max(ny, crest), fx, fy, 0.095);
    }

    triggerEntryWave() {
      // Gentle sweeping splash across the crest on landing
      const steps = 14;
      for (let i = 0; i < steps; i++) {
        const t = i / (steps - 1);
        const x = this.width * (0.15 + t * 0.7);
        const y = this.height * (0.64 - Math.sin(t * Math.PI) * 0.08);
        this.fluid.addImpulse(
          x / this.width,
          y / this.height,
          0.022,
          -0.028 * Math.sin(t * Math.PI + 0.3),
          0.09
        );
      }
    }

    bindEvents() {
      const homeStage = this.canvas.parentElement;
      const onPointerDown = (e) => {
        if (!this.active || this.pour || !e.isPrimary || e.button !== 0) return;
        if (e.target.closest('a, button, input, select, textarea, [contenteditable]')) return;
        const rect = this.canvas.getBoundingClientRect();
        this.pour = {
          pointerId: e.pointerId,
          x: e.clientX - rect.left,
          y: e.clientY - rect.top,
          startsAt: performance.now() + 320,
          pending: 0,
        };
      };

      const onPointerMove = (e) => {
        if (!this.active) return;
        const rect = this.canvas.getBoundingClientRect();
        const x = e.clientX - rect.left;
        const y = e.clientY - rect.top;
        if (this.pour?.pointerId === e.pointerId) {
          this.pour.x = x;
          this.pour.y = y;
        }

        if (!this.pointer.hasPrev) {
          this.pointer.prevX = x;
          this.pointer.prevY = y;
          this.pointer.hasPrev = true;
        }

        const dx = x - this.pointer.prevX;
        const dy = y - this.pointer.prevY;
        const dist = Math.hypot(dx, dy);

        if (dist > 0.5) {
          const subSteps = Math.min(8, Math.max(1, Math.ceil(dist / 16)));
          const sdx = dx / subSteps;
          const sdy = dy / subSteps;
          for (let s = 1; s <= subSteps; s++) {
            const ix = this.pointer.prevX + sdx * s;
            const iy = this.pointer.prevY + sdy * s;
            this.injectScreenImpulse(ix, iy, sdx * 1.35, sdy * 1.35);
          }
        }

        this.pointer.prevX = x;
        this.pointer.prevY = y;
      };

      const onPointerLeave = () => {
        this.pointer.hasPrev = false;
        this.pour = null;
      };

      const onPointerUp = (e) => {
        if (this.pour?.pointerId === e.pointerId) this.pour = null;
        if (e.pointerType !== 'mouse') this.pointer.hasPrev = false;
      };

      const onContextMenu = (e) => {
        if (this.pour) e.preventDefault();
      };
      const onResize = () => this.resize();

      homeStage.addEventListener('pointerdown', onPointerDown, { passive: true });
      homeStage.addEventListener('contextmenu', onContextMenu);
      window.addEventListener('pointermove', onPointerMove, { passive: true });
      window.addEventListener('pointerleave', onPointerLeave, { passive: true });
      window.addEventListener('pointerup', onPointerUp, { passive: true });
      window.addEventListener('pointercancel', onPointerUp, { passive: true });
      window.addEventListener('blur', onPointerLeave);
      window.addEventListener('resize', onResize);

      this._cleanup = () => {
        homeStage.removeEventListener('pointerdown', onPointerDown);
        homeStage.removeEventListener('contextmenu', onContextMenu);
        window.removeEventListener('pointermove', onPointerMove);
        window.removeEventListener('pointerleave', onPointerLeave);
        window.removeEventListener('pointerup', onPointerUp);
        window.removeEventListener('pointercancel', onPointerUp);
        window.removeEventListener('blur', onPointerLeave);
        window.removeEventListener('resize', onResize);
      };
    }

    updatePour(dt, now) {
      const falling = this.fallingParticles;
      const pour = this.pour;
      if (pour && now >= pour.startsAt) {
        pour.pending += 180 * dt;
        const amount = Math.floor(pour.pending);
        pour.pending -= amount;
        const spawn = Math.min(amount, LusionWaveEngine.pourCapacity - falling.length);
        for (let i = 0; i < spawn; i++) {
          const x = pour.x + (Math.random() - 0.5) * 22;
          const y = pour.y + (Math.random() - 0.5) * 10;
          falling.push({
            x, y,
            vx: (Math.random() - 0.5) * 145,
            vy: 50 + Math.random() * 100,
            angle: Math.random() * Math.PI * 2,
            spin: (Math.random() - 0.5) * 10,
            size: 8 + Math.random() * 9,
            shape: Math.floor(Math.random() * 4),
            life: 1.6,
            aboveCrest: y < this.crestY(x / this.width, this.time),
          });
        }
      }

      const hadParticles = falling.length > 0;
      let remaining = 0;
      for (const p of falling) {
        p.life -= dt;
        p.vy += 960 * dt;
        p.x += p.vx * dt;
        p.y += p.vy * dt;
        p.angle += p.spin * dt;
        if (p.life <= 0 || p.y > this.height + p.size) continue;

        const nx = p.x / this.width;
        const crest = this.crestY(nx, this.time);
        if (p.aboveCrest && p.y >= crest) {
          p.aboveCrest = false;
          p.vy *= -0.24;
          p.vx *= 1.3;
          p.life = Math.min(p.life, 0.52);
          this.fluid.addImpulse(nx, crest / this.height, p.vx * 0.00025, 0.035, 0.026);
        }

        const index = this.count + remaining;
        this.aCenter[index * 2] = p.x;
        this.aCenter[index * 2 + 1] = p.y;
        this.aAngle[index] = p.angle;
        this.aSize[index] = p.size;
        this.aShape[index] = p.shape;
        this.aAlpha[index] = Math.min(1, p.life / 0.4);
        falling[remaining++] = p;
      }
      falling.length = remaining;
      this.particleMesh.geometry.instanceCount = this.count + remaining;
      if (hadParticles) {
        this.attrSize.needsUpdate = true;
        this.attrShape.needsUpdate = true;
      }
    }

    updateParticles(dt) {
      const list = this.particles;
      if (!list) return;
      const W = this.width;
      const H = this.height;
      const t = this.time;
      const fluid = this.fluid;
      const velScale = Math.max(W, 800) * 2.25;
      const damp = Math.exp(-dt * 4.6);
      const fluidCoupling = 1 - Math.exp(-dt * 20.0);

      for (let i = 0; i < this.count; i++) {
        const p = list[i];

        // Dynamic ocean home position (heaves briskly with rolling waves)
        const nxHome = p.baseX / W;
        const swayX = Math.sin(t * 1.7 + p.phase + p.depth * 0.015) * 3.8;
        const swayY = Math.cos(t * 2.1 + p.phase) * 2.8;
        const hx = p.baseX + swayX;
        const crestHere = this.crestY(nxHome, t);
        const hy = crestHere + p.depth + swayY;

        // Sample 2D fluid velocity & vorticity at particle's current location
        const sample = fluid.sample(p.x / W, p.y / H);
        const fx = sample.fx * velScale;
        const fy = sample.fy * velScale;
        const fSpeed = Math.hypot(fx, fy);

        if (fSpeed > 1.5) {
          p.vx += (fx - p.vx) * fluidCoupling;
          p.vy += (fy - p.vy) * fluidCoupling;
        }

        // Fast, lively restoring wave buoyancy & gravity pull back toward ocean bed
        const ox = hx - p.x;
        const oy = hy - p.y;
        const springAtten = 1.0 / (1.0 + fSpeed * 0.003);
        const springX = 22.0 * springAtten;
        const springY = (oy > 0 ? 26.0 : 19.0) * springAtten;

        p.vx += ox * springX * dt;
        p.vy += oy * springY * dt;

        // Airborne spray droplets feel crisp downward gravity arc above the wave crest
        if (p.y < crestHere - 14) {
          p.vy += 420 * dt;
        }

        p.vx *= damp;
        p.vy *= damp;
        p.x += p.vx * dt;
        p.y += p.vy * dt;

        // Vorticity + brisk ambient spin
        p.angVel += (sample.w * 34.0 - p.angVel * 5.5) * dt;
        p.angle += (p.angVel + p.spinDir * 0.42) * dt;

        const idx2 = i * 2;
        this.aCenter[idx2] = p.x;
        this.aCenter[idx2 + 1] = p.y;
        this.aAngle[i] = p.angle;
        this.aAlpha[i] = p.alpha * (0.68 + 0.32 * Math.min(1, fSpeed / 120));
      }

      this.attrCenter.needsUpdate = true;
      this.attrAngle.needsUpdate = true;
      this.attrAlpha.needsUpdate = true;
    }

    tick = (ts) => {
      if (!this.active) return;
      if (!this.lastTs) this.lastTs = ts;
      const dt = Math.min(0.033, Math.max(0.004, (ts - this.lastTs) / 1000));
      this.lastTs = ts;
      this.time += dt;

      this.fluid.step(dt);
      this.updateParticles(dt);
      this.updatePour(dt, ts);

      if (this.renderer && this.scene && this.camera) {
        this.renderer.render(this.scene, this.camera);
      }

      this.rafId = requestAnimationFrame(this.tick);
    };

    start() {
      this.active = true;
      if (!this.rafId) {
        this.lastTs = 0;
        this.rafId = requestAnimationFrame(this.tick);
      }
    }

    pause() {
      this.active = false;
      this.pointer.hasPrev = false;
      this.pour = null;
      this.fallingParticles.length = 0;
      if (this.rafId) {
        cancelAnimationFrame(this.rafId);
        this.rafId = null;
      }
    }

    destroy() {
      this.pause();
      if (this._cleanup) this._cleanup();
      if (this.renderer) this.renderer.dispose();
    }
  }

  const canvas = document.getElementById('particleWave');
  if (!canvas || !window.THREE) return;

  const wave = new LusionWaveEngine(canvas);
  if (!wave.renderer) return;

  const homeStage = canvas.parentElement;
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
  function updatePlayback() {
    canvas.style.visibility = reducedMotion.matches ? 'hidden' : '';
    if (document.hidden || reducedMotion.matches || !homeStage.classList.contains('active')) {
      wave.pause();
    } else if (!wave.active) {
      wave.start();
      wave.triggerEntryWave();
    }
  }

  new MutationObserver(updatePlayback).observe(homeStage, { attributes: true, attributeFilter: ['class'] });
  reducedMotion.addEventListener('change', updatePlayback);
  document.addEventListener('visibilitychange', updatePlayback);
  updatePlayback();
})();
