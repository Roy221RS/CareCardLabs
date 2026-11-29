export function startWaveform(stream: MediaStream, canvas: HTMLCanvasElement): () => void {
  const AudioContextClass =
    window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (!AudioContextClass) return () => undefined;

  const context = new AudioContextClass();
  const source = context.createMediaStreamSource(stream);
  const analyser = context.createAnalyser();
  analyser.fftSize = 1024;
  source.connect(analyser);
  const data = new Uint8Array(analyser.frequencyBinCount);
  const ratio = window.devicePixelRatio || 1;
  canvas.width = canvas.clientWidth * ratio;
  canvas.height = canvas.clientHeight * ratio;
  const ctx = canvas.getContext("2d");
  if (!ctx) return () => void context.close();

  let frame = 0;
  const draw = () => {
    analyser.getByteTimeDomainData(data);
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.strokeStyle = "#0E7C7B";
    ctx.lineWidth = 2 * ratio;
    ctx.beginPath();
    const step = canvas.width / data.length;
    for (let i = 0; i < data.length; i += 1) {
      const y = (data[i] / 128) * (canvas.height / 2);
      if (i === 0) ctx.moveTo(0, y);
      else ctx.lineTo(i * step, y);
    }
    ctx.stroke();
    frame = requestAnimationFrame(draw);
  };
  draw();

  return () => {
    cancelAnimationFrame(frame);
    source.disconnect();
    void context.close();
  };
}

export function startDemoWaveform(canvas: HTMLCanvasElement): () => void {
  const ratio = window.devicePixelRatio || 1;
  canvas.width = canvas.clientWidth * ratio;
  canvas.height = canvas.clientHeight * ratio;
  const ctx = canvas.getContext("2d");
  if (!ctx) return () => undefined;
  let frame = 0;
  let tick = 0;
  const draw = () => {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.strokeStyle = "#0E7C7B";
    ctx.lineWidth = 2 * ratio;
    ctx.beginPath();
    for (let x = 0; x <= canvas.width; x += 4 * ratio) {
      const amplitude = Math.sin(x / 42 + tick) * Math.sin(x / 17 - tick * 0.6);
      const y = canvas.height / 2 + amplitude * canvas.height * 0.28;
      if (x === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.stroke();
    tick += 0.12;
    frame = requestAnimationFrame(draw);
  };
  draw();
  return () => cancelAnimationFrame(frame);
}
