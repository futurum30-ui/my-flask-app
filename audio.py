# app.py
from flask import Flask, render_template_string

app = Flask(__name__)

AUDIO_REACTOR_HTML = r"""<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
  <title>음악 반응형 애니메이션 • Web Audio API</title>
  <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
  <style>
    :root{
      --safe-bottom: env(safe-area-inset-bottom, 0px);
    }
    body { margin: 0; background:#0b0f16; }
    #viz-canvas{
      position:fixed; inset:0; z-index:-1; width:100vw; height:100vh; display:block;
      pointer-events:none; background:#0b0f16;
    }
    .audio-reactor-control{
      background:rgba(255,255,255,0.6); border-radius:.6rem; padding:1rem 1rem;
      backdrop-filter: blur(6px); margin-top:1rem;
    }
    .mini { font-size: .85rem; }
    footer{
      position:fixed; left:0; right:0; bottom:0; background:rgba(0,0,0,.55); color:#fff;
      font-size:12px; line-height:1; padding:8px 10px calc(8px + var(--safe-bottom));
      text-align:center; z-index:1;
    }
    /* 고급 옵션(details) 기본 닫힘 + 작게 */
    details.reactor-adv { margin-top:.5rem; }
    details.reactor-adv summary{
      cursor:pointer; user-select:none; list-style:none; outline:none;
      padding:.25rem .5rem; border-radius:.4rem; background:rgba(0,0,0,.08);
      display:inline-block;
    }
    details.reactor-adv[open] summary { background:rgba(0,0,0,.12); }
    @media (max-width:576px){
      .audio-reactor-control .btn{ padding:.25rem .5rem; font-size:.9rem; }
      .form-label{ margin-bottom:.15rem; }
      .row.g-3 > [class*="col-"]{ margin-top:.5rem; }
    }
  </style>
</head>
<body>
  <div class="container">
    <section class="audio-reactor-control">
      <!-- 기본 노출: 시작/파일/정지 버튼만 -->
      <div class="d-flex flex-wrap gap-2 align-items-center">
        <button id="btnMic" class="btn btn-primary">🎙️ 마이크 시작</button>
        <label class="btn btn-outline-secondary mb-0">
          🎵 음악 파일 선택
          <input id="fileInput" type="file" accept="audio/*" hidden>
        </label>
        <button id="btnStop" class="btn btn-danger">⏹ 정지</button>
        <small id="statusText" class="ms-2 text-muted mini">대기 중…</small>
      </div>

      <!-- 고급 옵션: 접힘 상태 기본 -->
      <details class="reactor-adv" id="advPanel">
        <summary>⚙️ 고급 옵션 (감도·Smoothing·테마)</summary>
        <div class="row g-3 align-items-center mt-2">
          <!-- Threshold -->
          <div class="col-12 col-md-4">
            <label for="thSlider" class="form-label">감도 (Threshold) <span id="thVal" class="badge bg-dark">1.25</span></label>
            <input type="range" class="form-range" id="thSlider" min="1.05" max="1.80" step="0.01" value="1.25">
            <div class="mini text-muted">값이 낮을수록 더 쉽게 비트로 감지됩니다.</div>
          </div>
          <!-- Smoothing -->
          <div class="col-12 col-md-4">
            <label for="smSlider" class="form-label">Smoothing (0.00~0.99) <span id="smVal" class="badge bg-dark">0.80</span></label>
            <input type="range" class="form-range" id="smSlider" min="0.00" max="0.99" step="0.01" value="0.80">
            <div class="mini text-muted">값이 높을수록 파형이 더 부드럽습니다(반응은 느려짐).</div>
          </div>
          <!-- Theme -->
          <div class="col-12 col-md-4">
            <label for="themeSelect" class="form-label">테마 (컬러 팔레트)</label>
            <div class="d-flex gap-2">
              <select id="themeSelect" class="form-select">
                <option value="aurora">Aurora</option>
                <option value="sunset">Sunset</option>
                <option value="neon">Neon</option>
                <option value="ocean">Ocean</option>
                <option value="mono">Mono</option>
              </select>
              <button id="btnReset" class="btn btn-outline-secondary">초기화</button>
            </div>
            <div class="mini text-muted mt-1">팔레트에 따라 배경/스펙트럼/펄스 색이 바뀝니다.</div>
          </div>
        </div>
      </details>
    </section>
  </div>

  <canvas id="viz-canvas" aria-hidden="true"></canvas>
  <footer>Web Audio API 데모 • 마이크는 HTTPS(또는 localhost)에서만 동작 • iOS는 버튼 클릭 직후만 재생 허용</footer>

  <script>
  (() => {
    // ===== Elements =====
    const btnMic = document.getElementById('btnMic');
    const btnStop = document.getElementById('btnStop');
    const fileInput = document.getElementById('fileInput');
    const statusText = document.getElementById('statusText');
    const canvas = document.getElementById('viz-canvas');
    const ctx = canvas.getContext('2d');

    const thSlider = document.getElementById('thSlider');
    const smSlider = document.getElementById('smSlider');
    const thVal = document.getElementById('thVal');
    const smVal = document.getElementById('smVal');
    const themeSelect = document.getElementById('themeSelect');
    const btnReset = document.getElementById('btnReset');
    const footerEl = document.querySelector('footer');

    // ===== Audio =====
    let audioCtx, analyser, sourceNode, audioEl, rafId;
    let dataArray, freqArray;
    let started = false;

    // ===== Controls (with persistence) =====
    const store = {
      get k(){ return JSON.parse(localStorage.getItem('audio_reactor_cfg') || '{}'); },
      set(v){ localStorage.setItem('audio_reactor_cfg', JSON.stringify(v)); }
    };
    function loadCfg(){
      const cfg = store.k;
      if(cfg.th !== undefined && thSlider) thSlider.value = cfg.th;
      if(cfg.sm !== undefined && smSlider) smSlider.value = cfg.sm;
      if(cfg.theme && themeSelect) themeSelect.value = cfg.theme;
      updateLabels();
    }
    function saveCfg(){
      const v = {};
      if(thSlider) v.th = +thSlider.value;
      if(smSlider) v.sm = +smSlider.value;
      if(themeSelect) v.theme = themeSelect.value;
      store.set(v);
    }
    function updateLabels(){
      if(thVal && thSlider) thVal.textContent = (+thSlider.value).toFixed(2);
      if(smVal && smSlider) smVal.textContent = (+smSlider.value).toFixed(2);
    }

    // ===== Beat detection =====
    let energyEMA = 0;
    let beatPulse = 0; // 0..1

    // ===== Resize =====
    function resize() {
      const dpr = window.devicePixelRatio || 1;
      canvas.width = Math.floor(canvas.clientWidth * dpr);
      canvas.height = Math.floor(canvas.clientHeight * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }
    window.addEventListener('resize', resize);
    resize();

    // ===== Footer & Safe Area 보정 =====
    function getFooterHeightPx(){
      return footerEl ? footerEl.offsetHeight : 0;
    }

    // ===== Audio init =====
    function ensureAudioContext() {
      if (!audioCtx) {
        audioCtx = new (window.AudioContext || window.webkitAudioContext)();
        analyser = audioCtx.createAnalyser();
        analyser.fftSize = 2048;
        analyser.smoothingTimeConstant = smSlider ? +smSlider.value : 0.8;
        dataArray = new Uint8Array(analyser.fftSize);
        freqArray = new Uint8Array(analyser.frequencyBinCount);
      }
    }

    function stopAll() {
      started = false;
      cancelAnimationFrame(rafId);
      if (sourceNode && sourceNode.mediaStream) {
        sourceNode.mediaStream.getTracks().forEach(t => t.stop());
      }
      if (audioEl) { audioEl.pause(); audioEl.src=''; audioEl.remove(); audioEl=null; }
      try { sourceNode && sourceNode.disconnect(); } catch {}
      try { analyser && analyser.disconnect(); } catch {}
      sourceNode = null; energyEMA = 0; beatPulse = 0;
      setStatus('정지됨');
    }
    function setStatus(msg){ statusText.textContent = msg; }

    function detectBeat() {
      analyser.getByteTimeDomainData(dataArray);
      let sumSq = 0;
      for (let i=0;i<dataArray.length;i++){
        const centered = dataArray[i]-128;
        sumSq += centered*centered;
      }
      const rms = Math.sqrt(sumSq / dataArray.length);
      const energy = rms;

      // EMA alpha: smoothing 높을수록 덜 민감
      const sm = smSlider ? +smSlider.value : 0.8;
      const emaAlpha = Math.max(0.02, 0.20 - Math.min(sm, 0.18)); // 0.02~0.20
      energyEMA = energyEMA === 0 ? energy : (emaAlpha*energy + (1-emaAlpha)*energyEMA);

      const ratio = energyEMA ? (energy / energyEMA) : 1;
      const th = thSlider ? +thSlider.value : 1.25;
      const isBeat = ratio > th;
      if (isBeat) beatPulse = 1; else beatPulse = Math.max(0, beatPulse - 0.05);
      return { rms, isBeat, ratio };
    }

    // ===== Themes =====
    const themes = {
      aurora:{
        bgH1:[200,300], bgH2:[20,120],
        barHue:(i,b)=> lerp(200,20, i/(b-1)),
        barLight:(v)=> 30 + (v/255)*40,
        ringHue:(mid)=> lerp(160,320, mid/255)
      },
      sunset:{
        bgH1:[10,40], bgH2:[300,340],
        barHue:(i,b)=> lerp(340,20, i/(b-1)),
        barLight:(v)=> 35 + (v/255)*45,
        ringHue:(mid)=> lerp(10,60, mid/255)
      },
      neon:{
        bgH1:[290,330], bgH2:[120,180],
        barHue:(i,b)=> lerp(300,160, i/(b-1)),
        barLight:(v)=> 50 + (v/255)*35,
        ringHue:(mid)=> lerp(280,100, mid/255)
      },
      ocean:{
        bgH1:[180,210], bgH2:[200,250],
        barHue:(i,b)=> lerp(200,220, i/(b-1)),
        barLight:(v)=> 40 + (v/255)*35,
        ringHue:(mid)=> lerp(180,220, mid/255)
      },
      mono:{
        bgH1:[0,0], bgH2:[0,0],
        barHue:(i,b)=> 0,
        barLight:(v)=> 30 + (v/255)*50,
        ringHue:(mid)=> 0
      }
    };
    function lerp(a,b,t){ return a + (b-a)*t; }
    function clamp(v,a,b){ return Math.max(a, Math.min(b,v)); }
    function avg(arr, from, to){ let s=0,n=0; for(let i=from;i<to;i++){ s+=arr[i]; n++; } return n? s/n : 0; }
    function map(v,inMin,inMax,outMin,outMax){ return outMin + ((v-inMin)/(inMax-inMin))*(outMax-outMin); }

    // ===== Draw =====
    function draw() {
      if(!started) return;

      analyser.getByteFrequencyData(freqArray);
      const len = freqArray.length;
      const low  = avg(freqArray, 0, Math.floor(len*0.15));
      const mid  = avg(freqArray, Math.floor(len*0.15), Math.floor(len*0.5));
      const high = avg(freqArray, Math.floor(len*0.5), len);

      const pal = themes[themeSelect ? themeSelect.value : 'aurora'] || themes.aurora;

      // 푸터를 제외한 그리기 가능한 높이 계산
      const footerH = getFooterHeightPx();
      const w = canvas.clientWidth;
      const hTotal = canvas.clientHeight;
      const hAvail = Math.max(0, hTotal - footerH); // 푸터 위까지만 그림

      // Background gradient by theme (푸터 제외)
      const bg = ctx.createLinearGradient(0, 0, w, hAvail || 1);
      const h1 = lerp(pal.bgH1[0], pal.bgH1[1], map(low,0,255,0,1));
      const h2 = lerp(pal.bgH2[0], pal.bgH2[1], map(high,0,255,0,1));
      const sat = (themeSelect && themeSelect.value==='mono') ? 0 : 70;
      ctx.clearRect(0,0,w,hTotal);
      bg.addColorStop(0, `hsl(${h1}, ${sat}%, 12%)`);
      bg.addColorStop(1, `hsl(${h2}, ${sat}%, 12%)`);
      ctx.fillStyle = bg;
      ctx.fillRect(0,0,w,hAvail);

      // Beat ring (푸터 위에서 중앙 정렬)
      const { rms } = detectBeat();
      const cx = w/2, cy = hAvail/2;
      const baseRadius = Math.min(w, hAvail)*0.18;
      const radius = baseRadius * (1 + 0.6*beatPulse);
      const ringHue = pal.ringHue(mid);
      const ringAlpha = 0.5 + 0.5*beatPulse;

      if(hAvail > 0){
        ctx.beginPath();
        ctx.arc(cx, cy, radius, 0, Math.PI*2);
        ctx.closePath();
        ctx.strokeStyle = `hsla(${ringHue}, 100%, 70%, ${ringAlpha})`;
        ctx.lineWidth = 8*(1+beatPulse);
        ctx.stroke();
      }

      // Spectrum bars (푸터 위까지만)
      const bars = 64;
      const barW = w / bars;
      for (let i=0;i<bars;i++){
        const idx = Math.floor(i * (len / bars));
        const v = freqArray[idx];
        const maxBarH = Math.max(6, hAvail*0.22);
        const barH = map(v,0,255, 2, maxBarH);
        const x = i*barW;
        const y = Math.max(0, hAvail - barH);
        const hue = pal.barHue(i,bars);
        const light = pal.barLight(v);
        const saturation = (themeSelect && themeSelect.value==='mono') ? 0 : 90;
        ctx.fillStyle = `hsla(${hue}, ${saturation}%, ${light}%, 0.9)`;
        ctx.fillRect(x, y, Math.max(1, barW-2), barH);
      }

      rafId = requestAnimationFrame(draw);
    }

    // ===== Events =====
    document.getElementById('btnMic').addEventListener('click', async ()=>{
      try{
        ensureAudioContext();
        await audioCtx.resume();
        stopAll();
        setStatus('마이크 권한 요청 중…');
        const stream = await navigator.mediaDevices.getUserMedia({ audio:true, video:false });
        sourceNode = audioCtx.createMediaStreamSource(stream);
        sourceNode.connect(analyser);
        started = true;
        setStatus('마이크 입력 분석 중');
        draw();
      }catch(err){
        console.error(err);
        setStatus('마이크 시작 실패: '+(err.message||err));
        alert('마이크 권한 허용 + HTTPS(또는 localhost)에서 테스트하세요.');
      }
    });

    document.getElementById('fileInput').addEventListener('change', async (e)=>{
      const file = e.target.files?.[0];
      if(!file) return;
      try{
        ensureAudioContext();
        await audioCtx.resume();
        stopAll();
        const a = new Audio();
        a.src = URL.createObjectURL(file);
        a.crossOrigin = 'anonymous';
        a.loop = true;
        await a.play();
        audioEl = a;
        sourceNode = audioCtx.createMediaElementSource(audioEl);
        sourceNode.connect(analyser);
        analyser.connect(audioCtx.destination); // 출력 원치 않으면 제거
        started = true;
        setStatus(`파일 재생 중: ${file.name}`);
        draw();
      }catch(err){
        console.error(err);
        setStatus('파일 재생 실패: '+(err.message||err));
        alert('브라우저 자동재생 정책으로 막히면 버튼을 다시 눌러주세요.');
      }
    });

    document.getElementById('btnStop').addEventListener('click', ()=> stopAll());

    if(thSlider){
      thSlider.addEventListener('input', ()=>{ updateLabels(); saveCfg(); });
    }
    if(smSlider){
      smSlider.addEventListener('input', ()=>{
        updateLabels(); saveCfg();
        if(analyser) analyser.smoothingTimeConstant = clamp(+smSlider.value, 0.0, 0.99);
      });
    }
    if(themeSelect){
      themeSelect.addEventListener('change', ()=> saveCfg());
    }
    if(btnReset){
      btnReset.addEventListener('click', ()=>{
        if(thSlider) thSlider.value = 1.25;
        if(smSlider) smSlider.value = 0.80;
        if(themeSelect) themeSelect.value = 'aurora';
        updateLabels(); saveCfg();
        if(analyser) analyser.smoothingTimeConstant = 0.80;
      });
    }

    // init
    loadCfg();
  })();
  </script>

  <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/js/bootstrap.bundle.min.js"></script>
</body>
</html>"""

# === 라우트 ===
@app.route("/audio-reactor")
def audio_reactor():
    return render_template_string(AUDIO_REACTOR_HTML)

# 데모 인덱스 (메인 프로젝트에선 기존 index를 유지하세요)
@app.route("/")
def index():
    return '<div style="padding:20px;font-family:sans-serif;">' \
           '<h3>Demo Index</h3>' \
           '<p><a href="/audio-reactor">음악 반응형 애니메이션 페이지 열기</a></p>' \
           '<p>마이크는 HTTPS 또는 localhost에서만 동작합니다.</p>' \
           '</div>'

if __name__ == "__main__":
  app.run(debug=True)
