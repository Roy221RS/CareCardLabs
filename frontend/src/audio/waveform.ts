const BAR_COUNT = 30;
const BAR_GAP = 4;
const EDGE_PAD = 8;
const TOP_PAD = 12;
const MIN_BAR = 5;
const SMOOTHING = 0.32;

type PreparedCanvas = {
  ctx: CanvasRenderingContext2D;
  ratio: number;
};

function prepare(canvas: HTMLCanvasElement): PreparedCanvas | null {
  const ratio = window.devicePixelRatio || 1;
  canvas.width = Math.max(1, Math.round(canvas.clientWidth * ratio));
  canvas.height = Math.max(1, Math.round(canvas.clientHeight * ratio));
  const ctx = canvas.getContext("2d");
  return ctx ? { ctx, ratio } : null;
}

function palette(canvas: HTMLCanvasElement) {
  const style = getComputedStyle(document.documentElement);
  return {
    accent: style.getPropertyValue("--accent").trim() || "#064a49",
    soft: style.getPropertyValue("--accent-soft").trim() || "#e1f2f1",
    divider: style.getPropertyValue("--divider").trim() || "#e7e7e7",
  };
}

function roundedBar(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  width: number,
  height: number,
  radius: number,
) {
  const r = Math.min(radius, width / 2, height / 2);
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.lineTo(x + width - r, y);
  ctx.quadraticCurveTo(x + width, y, x + width, y + r);
  ctx.lineTo(x + width, y + height - r);
  ctx.quadraticCurveTo(x + width, y + height, x + width - r, y + height);
  ctx.lineTo(x + r, y + height);
  ctx.quadraticCurveTo(x, y + height, x, y + height - r);
  ctx.lineTo(x, y + r);
  ctx.quadraticCurveTo(x, y, x + r, y);
  ctx.closePath();
}

function renderEqualizer(
  canvas: HTMLCanvasElement,
  { ctx, ratio }: PreparedCanvas,
  levels: number[],
) {
  const { accent, soft, divider } = palette(canvas);
  ctx.clearRect(0, 0, canvas.width, canvas.height);

  const padX = EDGE_PAD * ratio;
  const padY = TOP_PAD * ratio;
  const usableWidth = canvas.width - padX * 2;
  const gap = BAR_GAP * ratio;
  const barWidth = Math.max(2 * ratio, (usableWidth - gap * (BAR_COUNT - 1)) / BAR_COUNT);
  const maxHeight = canvas.height - padY * 2;

  ctx.globalAlpha = 0.65;
  ctx.fillStyle = divider;
  ctx.fillRect(padX, canvas.height - padY, usableWidth, Math.max(1, ratio));
  ctx.globalAlpha = 1;

  levels.forEach((level, index) => {
    const height = Math.max(MIN_BAR * ratio, Math.min(1, level) * maxHeight);
    const x = padX + index * (barWidth + gap);
    const y = canvas.height - padY - height;
    const gradient = ctx.createLinearGradient(0, y, 0, y + height);
    gradient.addColorStop(0, accent);
    gradient.addColorStop(1, soft);
    ctx.fillStyle = gradient;
    roundedBar(ctx, x, y, barWidth, height, Math.min(barWidth / 2, 4 * ratio));
    ctx.fill();
  });
}

function prefersReducedMotion(): boolean {
  return window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
}

export function startWaveform(stream: MediaStream, canvas: HTMLCanvasElement): () => void {
  const AudioContextClass =
    window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (!AudioContextClass) return () => undefined;

  const context = new AudioContextClass();
  const source = context.createMediaStreamSource(stream);
  const analyser = context.createAnalyser();
  analyser.fftSize = 1024;
  analyser.smoothingTimeConstant = 0.8;
  source.connect(analyser);

  const data = new Uint8Array(analyser.frequencyBinCount);
  const prepared = prepare(canvas);
  if (!prepared) {
    source.disconnect();
    void context.close();
    return () => undefined;
  }

  const levels = Array.from({ length: BAR_COUNT }, () => 0.08);
  const reducedMotion = prefersReducedMotion();
  let frame = 0;

  const draw = () => {
    analyser.getByteTimeDomainData(data);
    const bucket = data.length / BAR_COUNT;

    for (let bar = 0; bar < BAR_COUNT; bar += 1) {
      const start = Math.floor(bar * bucket);
      const end = Math.max(start + 1, Math.floor((bar + 1) * bucket));
      let sum = 0;
      for (let index = start; index < end; index += 1) {
        const sample = (data[index] - 128) / 128;
        sum += sample * sample;
      }
      const rms = Math.sqrt(sum / (end - start));
      const target = Math.min(1, 0.08 + rms * 3.4);
      levels[bar] += (target - levels[bar]) * SMOOTHING;
    }

    renderEqualizer(canvas, prepared, levels);
    if (!reducedMotion) frame = requestAnimationFrame(draw);
  };

  draw();

  return () => {
    cancelAnimationFrame(frame);
    source.disconnect();
    void context.close();
  };
}

export function startDemoWaveform(canvas: HTMLCanvasElement): () => void {
  const prepared = prepare(canvas);
  if (!prepared) return () => undefined;

  const levels = Array.from({ length: BAR_COUNT }, (_, index) =>
    0.18 + Math.abs(Math.sin(index * 0.55) * Math.cos(index * 0.19)) * 0.5,
  );
  const reducedMotion = prefersReducedMotion();
  let frame = 0;
  let tick = 0;

  const draw = () => {
    for (let index = 0; index < BAR_COUNT; index += 1) {
      const wave = Math.abs(
        Math.sin(tick * 0.7 + index * 0.55) * Math.cos(tick * 0.31 + index * 0.19),
      );
      const target = 0.14 + wave * 0.68;
      levels[index] += (target - levels[index]) * SMOOTHING;
    }
    renderEqualizer(canvas, prepared, levels);
    if (!reducedMotion) {
      tick += 0.08;
      frame = requestAnimationFrame(draw);
    }
  };

  draw();

  return () => cancelAnimationFrame(frame);
}
