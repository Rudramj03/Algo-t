/* Particle background canvas animation */
(function () {
  const canvas = document.getElementById('particle-bg');
  if (!canvas) return;

  const mq = (q) => window.matchMedia && window.matchMedia(q).matches;

  // Bail out entirely — and drop the canvas — when the animation would be
  // unwelcome or too costly:
  //   • reduced-motion users asked for no animation
  //   • phones/tablets: a full-viewport per-frame repaint behind a blurred,
  //     scrolling dashboard is the main source of jank, for pure decoration
  //   • low-core devices that have better things to do
  const unwanted = mq('(prefers-reduced-motion: reduce)') ||
                   mq('(max-width: 860px)') || mq('(pointer: coarse)') ||
                   (navigator.hardwareConcurrency || 8) <= 4;
  if (unwanted) { canvas.remove(); return; }

  const ctx = canvas.getContext('2d', { alpha: true, desynchronized: true });
  let W, H, particles = [];
  const N = 60;
  const drawLines = true;
  const LINK_DIST = 120;

  let resizeTimer;
  function resize() {
    // Cap the backing store at 1x: this is a soft, out-of-focus decorative
    // layer, so a retina-resolution buffer costs fill rate for nothing.
    W = canvas.width = window.innerWidth;
    H = canvas.height = window.innerHeight;
  }
  window.addEventListener('resize', () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(resize, 150);
  });
  resize();

  function rand(min, max) { return Math.random() * (max - min) + min; }

  function Particle() {
    this.reset();
  }
  Particle.prototype.reset = function () {
    this.x = rand(0, W);
    this.y = rand(0, H);
    this.vx = rand(-0.3, 0.3);
    this.vy = rand(-0.3, 0.3);
    this.r = rand(1, 2.5);
    this.alpha = rand(0.1, 0.5);
    const hues = [210, 190, 250, 170];
    this.hue = hues[Math.floor(Math.random() * hues.length)];
    // Built once per reset instead of re-serialised on every frame.
    this.color = `hsla(${this.hue},70%,60%,${this.alpha})`;
  };
  Particle.prototype.update = function () {
    this.x += this.vx;
    this.y += this.vy;
    if (this.x < 0 || this.x > W || this.y < 0 || this.y > H) this.reset();
  };

  for (let i = 0; i < N; i++) particles.push(new Particle());

  function drawConnections() {
    for (let i = 0; i < particles.length; i++) {
      for (let j = i + 1; j < particles.length; j++) {
        const dx = particles[i].x - particles[j].x;
        const dy = particles[i].y - particles[j].y;
        const dist = Math.sqrt(dx * dx + dy * dy);
        if (dist < LINK_DIST) {
          const alpha = (1 - dist / LINK_DIST) * 0.08;
          ctx.strokeStyle = `rgba(99,179,237,${alpha})`;
          ctx.lineWidth = 0.8;
          ctx.beginPath();
          ctx.moveTo(particles[i].x, particles[i].y);
          ctx.lineTo(particles[j].x, particles[j].y);
          ctx.stroke();
        }
      }
    }
  }

  let rafId = null;
  function frame() {
    ctx.clearRect(0, 0, W, H);
    particles.forEach(p => {
      p.update();
      ctx.beginPath();
      ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
      ctx.fillStyle = p.color;
      ctx.fill();
    });
    if (drawLines) drawConnections();
    rafId = requestAnimationFrame(frame);
  }

  function start() { if (rafId === null) frame(); }
  function stop() {
    if (rafId !== null) { cancelAnimationFrame(rafId); rafId = null; }
  }

  // Don't burn cycles animating an off-screen tab.
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) stop(); else start();
  });

  start();
})();
