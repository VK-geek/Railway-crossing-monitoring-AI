// Railway Crossing Gate Inspector Frontend Logic

let currentSource = 'gate_video_oberhaun';

// Fetch current source on load
async function fetchSources() {
  try {
    const res = await fetch('/api/sources');
    const data = await res.json();
    currentSource = data.current;
    updateSourceButtons(currentSource);
    document.getElementById('currentSourceName').textContent = data.available[currentSource] || currentSource;
  } catch (err) {
    console.error('Error fetching sources:', err);
  }
}

// Switch video source
async function selectSource(key) {
  try {
    const res = await fetch('/api/set_source', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ source_key: key })
    });
    const data = await res.json();
    if (data.success) {
      currentSource = key;
      updateSourceButtons(key);
      fetchSources();
      // Force reload stream
      reloadStream();
    }
  } catch (err) {
    console.error('Failed to set source:', err);
  }
}

function reloadStream() {
  const img = document.getElementById('liveFeed');
  img.src = '/video_feed?t=' + new Date().getTime();
}

function updateSourceButtons(activeKey) {
  document.querySelectorAll('.source-btn').forEach(btn => {
    btn.classList.remove('active');
    const onclickAttr = btn.getAttribute('onclick') || '';
    if (onclickAttr.includes(activeKey)) {
      btn.classList.add('active');
    }
  });
}

// Handle Photo/Video Upload
async function handleFileUpload(event) {
  const file = event.target.files[0];
  if (!file) return;

  const statusBox = document.getElementById('uploadStatus');
  statusBox.style.display = 'block';
  statusBox.textContent = `Uploading and analyzing ${file.name}...`;

  const formData = new FormData();
  formData.append('file', file);

  try {
    const response = await fetch('/api/upload', {
      method: 'POST',
      body: formData
    });
    const result = await response.json();
    
    if (result.success) {
      statusBox.textContent = `✓ Uploaded: ${result.filename} | Detected: GATE ${result.state} (${result.angle}°)`;
      fetchSources();
      reloadStream();
      
      // Clear file input
      event.target.value = '';
      
      // Auto-hide status after 6 seconds
      setTimeout(() => {
        statusBox.style.display = 'none';
      }, 6000);
    } else {
      statusBox.textContent = `Upload failed: ${result.message || 'Error'}`;
    }
  } catch (err) {
    statusBox.textContent = `Error uploading file: ${err.message}`;
  }
}

// Wire up Drag and Drop
const dropzone = document.getElementById('dropzone');
if (dropzone) {
  ['dragenter', 'dragover'].forEach(eventName => {
    dropzone.addEventListener(eventName, (e) => {
      e.preventDefault();
      dropzone.style.borderColor = '#3b82f6';
      dropzone.style.background = 'rgba(59, 130, 246, 0.15)';
    }, false);
  });

  ['dragleave', 'drop'].forEach(eventName => {
    dropzone.addEventListener(eventName, (e) => {
      e.preventDefault();
      dropzone.style.borderColor = 'rgba(59, 130, 246, 0.35)';
      dropzone.style.background = 'rgba(59, 130, 246, 0.05)';
    }, false);
  });

  dropzone.addEventListener('drop', (e) => {
    const dt = e.dataTransfer;
    const files = dt.files;
    if (files.length > 0) {
      const fileInput = document.getElementById('fileInput');
      fileInput.files = files;
      handleFileUpload({ target: { files: files, value: '' } });
    }
  });
}

// Poll telemetry every 250ms
async function pollTelemetry() {
  try {
    const res = await fetch('/api/status');
    const data = await res.json();
    renderTelemetry(data);
  } catch (err) {
    // console.log('Polling telemetry...');
  }
}

function renderTelemetry(data) {
  if (!data) return;

  const state = data.gate_state || data.system_state || 'UNKNOWN';
  const angle = data.boom_angle !== undefined ? data.boom_angle : 0.0;
  const ptz = data.ptz_status ? data.ptz_status.current_preset : 'GATE_MONITOR';
  const train = data.train_detected ? 'YES' : 'NO';

  // 1. Floating badge over video
  const statusText = document.getElementById('statusText');
  const statusLight = document.getElementById('statusLight');
  const statusAngle = document.getElementById('statusAngle');

  statusText.textContent = 'GATE ' + state;
  statusAngle.textContent = `Boom Angle: ${angle.toFixed(1)}°`;

  const isGateClosed = (state.includes('CLOSED') || data.system_state === 'EMERGENCY_TRESPASS' || data.system_state === 'GATE_CLOSED' || data.system_state === 'TRACK_WATCH_MODE' || data.system_state === 'TRAIN_APPROACHING');
  const isTrain = !!data.train_detected;
  const trespassCount = data.trespass_count || 0;

  // STRICT DANGER CONDITION: Train present + Gate Closed + Person inside restricted zone
  const isDanger = (isTrain && isGateClosed && trespassCount > 0) || (data.system_state === 'EMERGENCY_TRESPASS');

  // Color & banner mappings
  let stateClass = 'unknown';
  let icon = '❓';
  let bannerTitle = 'GATE ' + state;
  let subText = 'Analyzing boom line and crossing safety...';

  if (isDanger) {
    stateClass = 'danger';
    icon = '🚨';
    bannerTitle = 'DANGER: PERSON ON TRACKS';
    subText = `CRITICAL ALERT: Train approaching with ${trespassCount} person(s) inside crossing zone!`;
    statusLight.style.background = '#ef4444';
    statusLight.style.boxShadow = '0 0 16px #ef4444';
  } else if (isTrain && isGateClosed) {
    stateClass = 'train-approaching';
    icon = '🚂';
    bannerTitle = 'INCOMING TRAIN DETECTED';
    subText = 'Gate confirmed closed. Crossing zone clear. Train approaching safely.';
    statusLight.style.background = '#f59e0b';
    statusLight.style.boxShadow = '0 0 12px #f59e0b';
  } else if (state.includes('CLOSED')) {
    stateClass = 'closed';
    icon = '🔒';
    bannerTitle = 'GATE CLOSED · SECURED';
    subText = 'Barrier horizontal across road. Crossing clear & guarded.';
    statusLight.style.background = '#3b82f6';
    statusLight.style.boxShadow = '0 0 10px #3b82f6';
  } else if (state.includes('CLOSING')) {
    stateClass = 'closing';
    icon = '🟡';
    bannerTitle = 'GATE CLOSING';
    subText = 'Barrier descending across the road. Clear the crossing immediately.';
    statusLight.style.background = '#f59e0b';
    statusLight.style.boxShadow = '0 0 10px #f59e0b';
  } else if (state.includes('OPEN')) {
    stateClass = 'open';
    icon = '🟢';
    bannerTitle = 'GATE OPEN · ALL CLEAR';
    subText = 'Barrier is vertical. Safe for road & pedestrian crossing.';
    statusLight.style.background = '#10b981';
    statusLight.style.boxShadow = '0 0 10px #10b981';
  }

  // 2. Large State Banner
  const banner = document.getElementById('stateBannerLarge');
  banner.className = 'state-banner-large ' + stateClass;
  document.getElementById('bannerIcon').textContent = icon;
  document.getElementById('bannerState').textContent = bannerTitle;
  document.getElementById('bannerSub').textContent = subText;

  // 3. Angle Gauge
  document.getElementById('gaugeValue').textContent = `${angle.toFixed(1)}°`;
  const percentage = Math.min(100, Math.max(0, (angle / 90.0) * 100));
  document.getElementById('gaugeFill').style.width = `${percentage}%`;

  // 4. Metrics Grid
  document.getElementById('metricConf').textContent = `${Math.min(100, Math.round((angle > 0 ? 0.95 : 0.4) * 100))}%`;
  document.getElementById('metricPTZ').textContent = ptz;
  document.getElementById('metricTrain').textContent = train;

  // 5. Events stream
  if (data.events && data.events.length > 0) {
    const stream = document.getElementById('eventStream');
    stream.innerHTML = data.events.map(ev => `
      <div class="log-entry">
        <span class="time">[${ev.time}]</span>
        <strong>${ev.type}:</strong> ${ev.message}
      </div>
    `).join('');
    document.getElementById('logCount').textContent = `${data.events.length} events`;
  }
}

// Initial boot
window.addEventListener('DOMContentLoaded', () => {
  fetchSources();
  setInterval(pollTelemetry, 300);
});

// ==========================================
// Interactive ROI Calibrator Logic
// ==========================================
let isEditingRoi = false;
let roiPoints = [
  { x: 0.16, y: 0.54, label: 'P1: Top-Left' },
  { x: 0.82, y: 0.64, label: 'P2: Top-Right' },
  { x: 0.92, y: 0.89, label: 'P3: Bottom-Right' },
  { x: 0.06, y: 0.85, label: 'P4: Bottom-Left' }
];
let activeDragIdx = null;

const canvas = document.getElementById('roiEditorCanvas');
const ctx = canvas ? canvas.getContext('2d') : null;

async function loadRoiFromBackend() {
  try {
    const res = await fetch('/api/roi');
    const data = await res.json();
    if (data.crossing_zone_roi && data.crossing_zone_roi.polygon_normalized) {
      const poly = data.crossing_zone_roi.polygon_normalized;
      const labels = ['P1: Top-Left', 'P2: Top-Right', 'P3: Bottom-Right', 'P4: Bottom-Left'];
      roiPoints = poly.map((pt, i) => ({
        x: pt[0],
        y: pt[1],
        label: labels[i] || `P${i+1}`
      }));
    }
  } catch (err) {
    console.error('Failed to load ROI config:', err);
  }
}

function syncCanvasSize() {
  if (!canvas) return;
  const feedImg = document.getElementById('liveFeed');
  if (feedImg) {
    canvas.width = feedImg.clientWidth || 800;
    canvas.height = feedImg.clientHeight || 600;
  }
}

function drawRoiEditor() {
  if (!ctx || !canvas) return;
  syncCanvasSize();
  ctx.clearRect(0, 0, canvas.width, canvas.height);

  const w = canvas.width;
  const h = canvas.height;
  const isDragging = (activeDragIdx !== null);

  // 1. Draw Shaded Polygon (Lighter when dragging so user clearly sees image beneath)
  ctx.beginPath();
  roiPoints.forEach((pt, i) => {
    const px = pt.x * w;
    const py = pt.y * h;
    if (i === 0) ctx.moveTo(px, py);
    else ctx.lineTo(px, py);
  });
  ctx.closePath();
  ctx.fillStyle = isDragging ? 'rgba(239, 68, 68, 0.08)' : 'rgba(239, 68, 68, 0.22)';
  ctx.fill();

  // 2. Dashed Border
  ctx.setLineDash([8, 4]);
  ctx.strokeStyle = '#fbbf24';
  ctx.lineWidth = isDragging ? 1.5 : 2;
  ctx.stroke();

  // 3. Draw Unobtrusive Precision Handles (Zero-Occlusion)
  ctx.setLineDash([]);
  roiPoints.forEach((pt, i) => {
    const px = pt.x * w;
    const py = pt.y * h;
    const isThisPointDragged = (activeDragIdx === i);

    // Glowing circle
    ctx.beginPath();
    ctx.arc(px, py, isThisPointDragged ? 9 : 7, 0, Math.PI * 2);
    ctx.fillStyle = isThisPointDragged ? '#3b82f6' : '#ef4444';
    ctx.fill();
    ctx.lineWidth = 1.5;
    ctx.strokeStyle = '#ffffff';
    ctx.stroke();

    // Center pinpoint
    ctx.beginPath();
    ctx.arc(px, py, 2, 0, Math.PI * 2);
    ctx.fillStyle = '#ffffff';
    ctx.fill();

    // Crosshair precision guides when dragging (NO text blocks the target image!)
    if (isThisPointDragged) {
      ctx.strokeStyle = 'rgba(255, 255, 255, 0.9)';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(px - 16, py); ctx.lineTo(px - 4, py);
      ctx.moveTo(px + 4, py); ctx.lineTo(px + 16, py);
      ctx.moveTo(px, py - 16); ctx.lineTo(px, py - 4);
      ctx.moveTo(px, py + 4); ctx.lineTo(px, py + 16);
      ctx.stroke();
    }

    // Do NOT draw large text while dragging - only minimal "P1"-"P4" when stationary
    if (!isDragging) {
      ctx.font = 'bold 9px "JetBrains Mono", monospace';
      const label = `P${i + 1}`;
      const tw = ctx.measureText(label).width;
      const offsetX = (pt.x > 0.5) ? 10 : -10 - tw - 4;
      const offsetY = (pt.y > 0.5) ? 10 : -10;
      const tagX = Math.min(w - tw - 6, Math.max(4, px + offsetX));
      const tagY = Math.min(h - 4, Math.max(14, py + offsetY));

      ctx.fillStyle = 'rgba(15, 23, 42, 0.8)';
      ctx.fillRect(tagX - 3, tagY - 9, tw + 6, 12);
      ctx.strokeStyle = 'rgba(251, 191, 36, 0.5)';
      ctx.lineWidth = 1;
      ctx.strokeRect(tagX - 3, tagY - 9, tw + 6, 12);
      ctx.fillStyle = '#ffffff';
      ctx.fillText(label, tagX, tagY);
    }
  });
}

function toggleRoiEditor() {
  isEditingRoi = !isEditingRoi;
  const btn = document.getElementById('btnEditRoi');
  const toolbar = document.getElementById('roiEditorToolbar');
  if (isEditingRoi) {
    if (btn) btn.classList.add('active');
    if (canvas) canvas.style.display = 'block';
    if (toolbar) toolbar.style.display = 'flex';
    loadRoiFromBackend().then(() => {
      drawRoiEditor();
    });
  } else {
    closeRoiEditor();
  }
}

function closeRoiEditor() {
  isEditingRoi = false;
  const btn = document.getElementById('btnEditRoi');
  const toolbar = document.getElementById('roiEditorToolbar');
  if (btn) btn.classList.remove('active');
  if (canvas) canvas.style.display = 'none';
  if (toolbar) toolbar.style.display = 'none';
}

function resetRoiCalibration() {
  roiPoints = [
    { x: 0.16, y: 0.54, label: 'P1: Top-Left' },
    { x: 0.82, y: 0.64, label: 'P2: Top-Right' },
    { x: 0.92, y: 0.89, label: 'P3: Bottom-Right' },
    { x: 0.06, y: 0.85, label: 'P4: Bottom-Left' }
  ];
  drawRoiEditor();
}

async function saveRoiCalibration() {
  const poly = roiPoints.map(pt => [
    Math.round(pt.x * 1000) / 1000,
    Math.round(pt.y * 1000) / 1000
  ]);

  try {
    const res = await fetch('/api/save_roi', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ polygon: poly })
    });
    const data = await res.json();
    if (data.success) {
      alert('✓ Crossing Zone ROI successfully saved! Active detection updated.');
      closeRoiEditor();
      reloadStream();
    }
  } catch (err) {
    alert('Failed to save ROI: ' + err.message);
  }
}

// Mouse events for canvas dragging
if (canvas) {
  function getMousePos(e) {
    const rect = canvas.getBoundingClientRect();
    return {
      x: (e.clientX - rect.left) / canvas.width,
      y: (e.clientY - rect.top) / canvas.height,
      px: e.clientX - rect.left,
      py: e.clientY - rect.top
    };
  }

  canvas.addEventListener('mousedown', (e) => {
    const pos = getMousePos(e);
    const radius = 24; // click tolerance in px

    for (let i = 0; i < roiPoints.length; i++) {
      const hx = roiPoints[i].x * canvas.width;
      const hy = roiPoints[i].y * canvas.height;
      const dist = Math.hypot(pos.px - hx, pos.py - hy);
      if (dist <= radius) {
        activeDragIdx = i;
        break;
      }
    }
  });

  window.addEventListener('mousemove', (e) => {
    if (!isEditingRoi || activeDragIdx === null) return;
    const pos = getMousePos(e);
    roiPoints[activeDragIdx].x = Math.max(0, Math.min(1, pos.x));
    roiPoints[activeDragIdx].y = Math.max(0, Math.min(1, pos.y));
    drawRoiEditor();
  });

  window.addEventListener('mouseup', () => {
    activeDragIdx = null;
  });

  window.addEventListener('resize', () => {
    if (isEditingRoi) drawRoiEditor();
  });
}

// ==========================================
// Save & Download Clean Result Photo
// ==========================================
async function downloadCleanSnapshot() {
  const btnMain = document.getElementById('btnDownloadSnapshot');
  const btnHeader = document.getElementById('btnDownloadSnapshotHeader');
  const toast = document.getElementById('snapshotToast');
  const toastText = document.getElementById('snapshotToastText');

  const origMainText = btnMain ? btnMain.innerHTML : '';
  const origHeaderText = btnHeader ? btnHeader.innerHTML : '';

  if (btnMain) btnMain.innerHTML = '⏳ Generating Clean Snapshot...';
  if (btnHeader) btnHeader.innerHTML = '⏳ Saving...';

  try {
    const res = await fetch('/api/download_snapshot');
    if (!res.ok) {
      throw new Error(`Server returned HTTP ${res.status}`);
    }

    const disposition = res.headers.get('Content-Disposition') || '';
    let filename = 'Amrita_Crossing_Safety_Report.jpg';
    const match = disposition.match(/filename="?([^"]+)"?/);
    if (match && match[1]) {
      filename = match[1];
    }

    const blob = await res.blob();
    const downloadUrl = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = downloadUrl;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    window.URL.revokeObjectURL(downloadUrl);

    // Show toast feedback
    if (toast) {
      toast.style.display = 'flex';
      if (toastText) {
        toastText.innerHTML = `✓ Clean report photo downloaded: <strong>${filename}</strong> (Saved in <code>saved_reviews/</code>)`;
      }
      setTimeout(() => {
        toast.style.display = 'none';
      }, 7000);
    }
  } catch (err) {
    alert('Error saving snapshot: ' + err.message);
  } finally {
    if (btnMain) btnMain.innerHTML = origMainText;
    if (btnHeader) btnHeader.innerHTML = origHeaderText;
  }
}

// ==========================================
// Video Recording & Export Functions
// ==========================================
let isRecordingLive = false;
let recordSeconds = 0;
let recordInterval = null;

async function toggleVideoRecording() {
  const btnMain = document.getElementById('btnToggleRecord');
  const btnHeader = document.getElementById('btnToggleRecordHeader');
  const textMain = document.getElementById('recordBtnText');
  const textHeader = document.getElementById('recordHeaderBtnText');
  const toast = document.getElementById('snapshotToast');
  const toastText = document.getElementById('snapshotToastText');

  if (!isRecordingLive) {
    // START RECORDING
    try {
      const res = await fetch('/api/video/start_recording', { method: 'POST' });
      const data = await res.json();
      if (data.status === 'recording') {
        isRecordingLive = true;
        recordSeconds = 0;
        if (btnMain) btnMain.classList.add('recording');
        if (btnHeader) btnHeader.classList.add('recording');

        recordInterval = setInterval(() => {
          recordSeconds++;
          const mins = String(Math.floor(recordSeconds / 60)).padStart(2, '0');
          const secs = String(recordSeconds % 60).padStart(2, '0');
          const timerLabel = `⏹ Stop (${mins}:${secs})`;
          if (textMain) textMain.textContent = timerLabel;
          if (textHeader) textHeader.textContent = timerLabel;
        }, 1000);

        if (toast) {
          toast.style.display = 'flex';
          if (toastText) {
            toastText.innerHTML = `🔴 <strong>Recording live clip...</strong> Bounding boxes, gate angle & alerts are being captured.`;
          }
          setTimeout(() => { if (!isRecordingLive) toast.style.display = 'none'; }, 4000);
        }
      }
    } catch (err) {
      alert('Failed to start recording: ' + err.message);
    }
  } else {
    // STOP RECORDING & DOWNLOAD
    clearInterval(recordInterval);
    if (textMain) textMain.textContent = '⏳ Finalizing MP4 Video...';
    if (textHeader) textHeader.textContent = '⏳ Finalizing...';

    try {
      const res = await fetch('/api/video/stop_recording', { method: 'POST' });
      const data = await res.json();
      if (data.status === 'saved' && data.filename) {
        // Trigger browser download
        const a = document.createElement('a');
        a.href = data.download_url;
        a.download = data.filename;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);

        if (toast) {
          toast.style.display = 'flex';
          if (toastText) {
            toastText.innerHTML = `✓ Video clip saved & downloaded: <strong>${data.filename}</strong> (${data.duration}s, ${data.frames} frames, saved in <code>saved_reviews/</code>)`;
          }
          setTimeout(() => { toast.style.display = 'none'; }, 8000);
        }
      }
    } catch (err) {
      alert('Failed to stop recording: ' + err.message);
    } finally {
      isRecordingLive = false;
      if (btnMain) btnMain.classList.remove('recording');
      if (btnHeader) btnHeader.classList.remove('recording');
      if (textMain) textMain.textContent = '🎥 Record Video Clip';
      if (textHeader) textHeader.textContent = '🎥 Record Clip';
    }
  }
}

async function exportFullAnnotatedVideo() {
  const btn = document.getElementById('btnExportFullVideo');
  const toast = document.getElementById('snapshotToast');
  const toastText = document.getElementById('snapshotToastText');
  const origText = btn ? btn.innerHTML : '';

  if (btn) {
    btn.disabled = true;
    btn.innerHTML = '⏳ Rendering Full Video... (Please wait)';
  }

  if (toast) {
    toast.style.display = 'flex';
    if (toastText) {
      toastText.innerHTML = `⏳ Processing entire video frame-by-frame with fine-tuned YOLO & HUD... This takes ~10-15 seconds.`;
    }
  }

  try {
    const res = await fetch('/api/video/export_current_video', { method: 'POST' });
    const data = await res.json();
    if (data.success && data.filename) {
      const a = document.createElement('a');
      a.href = data.download_url;
      a.download = data.filename;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);

      if (toast && toastText) {
        toastText.innerHTML = `✓ Full annotated video ready: <strong>${data.filename}</strong> (${data.frames} frames processed! Saved in <code>saved_reviews/</code>)`;
      }
      setTimeout(() => { if (toast) toast.style.display = 'none'; }, 10000);
    } else {
      alert(data.error || 'Could not export video (make sure a video source is selected).');
      if (toast) toast.style.display = 'none';
    }
  } catch (err) {
    alert('Export error: ' + err.message);
    if (toast) toast.style.display = 'none';
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = origText;
    }
  }
}

// =====================================================================
// SCENE ROI CALIBRATION & TESTING STUDIO LOGIC
// =====================================================================

let studioProfiles = {};
let studioActiveProfile = '';
let studioPoints = [
  { x: 0.324, y: 0.571, label: 'P1: Top-Left' },
  { x: 0.749, y: 0.619, label: 'P2: Top-Right' },
  { x: 0.702, y: 0.857, label: 'P3: Bottom-Right' },
  { x: 0.064, y: 0.732, label: 'P4: Bottom-Left' }
];
let studioDragIdx = null;
let lastStudioTestResult = null;
let isStudioOpen = false;
let studioShowLabels = true;
let showQuickRoiLabels = true;

function toggleStudioLabels() {
  studioShowLabels = !studioShowLabels;
  const btn = document.getElementById('btnToggleStudioLabels');
  if (btn) {
    btn.innerHTML = studioShowLabels ? '👁️ Hide Labels' : '👁️ Show Labels';
    btn.classList.toggle('active', !studioShowLabels);
  }
  drawStudioCanvas();
}

function updateStudioCoordsBar() {
  if (studioPoints && studioPoints.length >= 4) {
    const ids = ['coordP1', 'coordP2', 'coordP3', 'coordP4'];
    for (let i = 0; i < 4; i++) {
      const el = document.getElementById(ids[i]);
      if (el && studioPoints[i]) {
        const xPct = Math.round(studioPoints[i].x * 100);
        const yPct = Math.round(studioPoints[i].y * 100);
        el.innerHTML = `<strong>P${i+1}:</strong> ${xPct}%, ${yPct}%`;
      }
    }
  }
}

// Open Studio Modal
async function openRoiStudio() {
  const modal = document.getElementById('roiStudioModal');
  if (!modal) return;
  modal.style.display = 'flex';
  isStudioOpen = true;

  // Initialize Canvas
  initStudioCanvas();

  // Load Profiles & Active ROI from Backend
  await loadStudioProfiles();

  // Set default reference image to current live frame
  grabLiveCameraFrame();
  setTimeout(() => {
    syncStudioCanvasSize();
    drawStudioCanvas();
  }, 120);
}

// Close Studio Modal
function closeRoiStudio() {
  const modal = document.getElementById('roiStudioModal');
  if (modal) modal.style.display = 'none';
  isStudioOpen = false;
}

// Fetch Profiles from Backend
async function loadStudioProfiles() {
  try {
    const res = await fetch('/api/roi');
    const data = await res.json();
    studioProfiles = data.profiles || {};
    studioActiveProfile = data.active_profile || '';

    // Update active profile pill
    const activeDisplay = document.getElementById('studioActiveProfileNameDisplay');
    if (activeDisplay) activeDisplay.textContent = studioActiveProfile || 'Default';

    // Populate dropdown
    const select = document.getElementById('studioProfileSelect');
    if (select) {
      select.innerHTML = '';
      Object.keys(studioProfiles).forEach(name => {
        const opt = document.createElement('option');
        opt.value = name;
        opt.textContent = name + (name === studioActiveProfile ? ' ★ (Active)' : '');
        select.appendChild(opt);
      });
      if (studioActiveProfile && studioProfiles[studioActiveProfile]) {
        select.value = studioActiveProfile;
        loadProfileIntoStudio(studioActiveProfile);
      } else if (Object.keys(studioProfiles).length > 0) {
        const first = Object.keys(studioProfiles)[0];
        select.value = first;
        loadProfileIntoStudio(first);
      }
    }
  } catch (err) {
    console.error('Failed to load ROI profiles:', err);
  }
}

function loadProfileIntoStudio(name) {
  const prof = studioProfiles[name];
  if (!prof) return;

  const nameInput = document.getElementById('studioInputProfileName');
  const descInput = document.getElementById('studioInputProfileDesc');
  if (nameInput) nameInput.value = prof.name || name;
  if (descInput) descInput.value = prof.description || '';

  if (prof.polygon_normalized && Array.isArray(prof.polygon_normalized)) {
    const labels = ['P1: Top-Left', 'P2: Top-Right', 'P3: Bottom-Right', 'P4: Bottom-Left'];
    studioPoints = prof.polygon_normalized.map((pt, i) => ({
      x: pt[0],
      y: pt[1],
      label: labels[i] || `P${i+1}`
    }));
  }

  drawStudioCanvas();
}

function onStudioProfileSelectChange() {
  const select = document.getElementById('studioProfileSelect');
  if (select && select.value) {
    loadProfileIntoStudio(select.value);
  }
}

function createNewStudioProfile() {
  const defaultName = `Scene Angle ${Object.keys(studioProfiles).length + 1}`;
  const name = prompt('Enter a name for the new Scene / Camera Profile:', defaultName);
  if (!name) return;

  const nameInput = document.getElementById('studioInputProfileName');
  const descInput = document.getElementById('studioInputProfileDesc');
  if (nameInput) nameInput.value = name;
  if (descInput) descInput.value = `Calibrated at ${new Date().toLocaleTimeString()}`;

  // Reset to clean default roadway trapezoid
  applyStudioPreset('road_trapezoid');
}

async function saveCurrentStudioProfile() {
  const nameInput = document.getElementById('studioInputProfileName');
  const descInput = document.getElementById('studioInputProfileDesc');
  const checkSetActive = document.getElementById('studioCheckSetActive');

  const name = nameInput ? nameInput.value.trim() : '';
  if (!name) {
    alert('Please enter a Profile Name before saving.');
    return;
  }

  const poly = studioPoints.map(p => [
    Math.round(p.x * 1000) / 1000,
    Math.round(p.y * 1000) / 1000
  ]);

  const payload = {
    name: name,
    description: descInput ? descInput.value.trim() : '',
    polygon: poly,
    set_active: checkSetActive ? checkSetActive.checked : true
  };

  try {
    const res = await fetch('/api/roi/save_profile', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (data.success) {
      alert(`✓ Profile '${name}' successfully saved!${payload.set_active ? ' Active for live detection.' : ''}`);
      await loadStudioProfiles();
      const select = document.getElementById('studioProfileSelect');
      if (select) select.value = name;
      reloadStream();
    } else {
      alert(data.error || 'Failed to save profile.');
    }
  } catch (err) {
    alert('Error saving profile: ' + err.message);
  }
}

async function activateCurrentStudioProfile() {
  const select = document.getElementById('studioProfileSelect');
  const name = select ? select.value : '';
  if (!name) return;

  try {
    const res = await fetch('/api/roi/set_active_profile', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: name })
    });
    const data = await res.json();
    if (data.success) {
      studioActiveProfile = name;
      const activeDisplay = document.getElementById('studioActiveProfileNameDisplay');
      if (activeDisplay) activeDisplay.textContent = name;
      alert(`⚡ Profile '${name}' is now ACTIVE for live railway crossing safety!`);
      await loadStudioProfiles();
      reloadStream();
    } else {
      alert(data.error || 'Failed to activate profile.');
    }
  } catch (err) {
    alert('Error activating profile: ' + err.message);
  }
}

async function deleteCurrentStudioProfile() {
  const select = document.getElementById('studioProfileSelect');
  const name = select ? select.value : '';
  if (!name) return;

  if (!confirm(`Are you sure you want to delete profile '${name}'?`)) return;

  try {
    const res = await fetch(`/api/roi/profile/${encodeURIComponent(name)}`, { method: 'DELETE' });
    const data = await res.json();
    if (data.success) {
      alert(`✓ Profile '${name}' deleted.`);
      await loadStudioProfiles();
    } else {
      alert(data.error || 'Could not delete profile.');
    }
  } catch (err) {
    alert('Error deleting profile: ' + err.message);
  }
}

// Reference Image Controls
function grabLiveCameraFrame() {
  const img = document.getElementById('studioRefImg');
  const label = document.getElementById('studioRefFileName');
  if (img) {
    img.src = '/api/roi/current_frame?t=' + Date.now();
  }
  if (label) {
    label.textContent = `Source: Live Frame (${new Date().toLocaleTimeString()})`;
  }
}

function handleStudioRefFileUpload(event) {
  const file = event.target.files[0];
  if (!file) return;

  const reader = new FileReader();
  reader.onload = (e) => {
    const img = document.getElementById('studioRefImg');
    const label = document.getElementById('studioRefFileName');
    if (img) img.src = e.target.result;
    if (label) label.textContent = `File: ${file.name}`;
  };
  reader.readAsDataURL(file);
}

function onStudioRefImageLoaded() {
  syncStudioCanvasSize();
  drawStudioCanvas();
  setTimeout(() => {
    syncStudioCanvasSize();
    drawStudioCanvas();
  }, 60);
}

// Interactive Canvas Functions
function initStudioCanvas() {
  const canvas = document.getElementById('studioRoiCanvas');
  if (!canvas) return;

  syncStudioCanvasSize();

  function getMouse(e) {
    const rect = canvas.getBoundingClientRect();
    return {
      x: (e.clientX - rect.left) / canvas.width,
      y: (e.clientY - rect.top) / canvas.height,
      px: e.clientX - rect.left,
      py: e.clientY - rect.top
    };
  }

  canvas.onmousedown = (e) => {
    const pos = getMouse(e);
    const radius = 24; // tolerance

    for (let i = 0; i < studioPoints.length; i++) {
      const hx = studioPoints[i].x * canvas.width;
      const hy = studioPoints[i].y * canvas.height;
      if (Math.hypot(pos.px - hx, pos.py - hy) <= radius) {
        studioDragIdx = i;
        break;
      }
    }
  };

  window.addEventListener('mousemove', (e) => {
    if (!isStudioOpen || studioDragIdx === null) return;
    const pos = getMouse(e);
    studioPoints[studioDragIdx].x = Math.max(0, Math.min(1, pos.x));
    studioPoints[studioDragIdx].y = Math.max(0, Math.min(1, pos.y));
    drawStudioCanvas();
  });

  window.addEventListener('mouseup', () => {
    studioDragIdx = null;
  });

  window.addEventListener('resize', () => {
    if (isStudioOpen) {
      syncStudioCanvasSize();
      drawStudioCanvas();
    }
  });
}

function syncStudioCanvasSize() {
  const canvas = document.getElementById('studioRoiCanvas');
  const img = document.getElementById('studioRefImg');
  const container = document.getElementById('studioCanvasContainer');
  if (canvas && img) {
    canvas.width = img.clientWidth || (container ? container.clientWidth : 800) || 800;
    canvas.height = img.clientHeight || (container ? container.clientHeight : 450) || 450;
  }
}

function drawStudioCanvas() {
  const canvas = document.getElementById('studioRoiCanvas');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  if (!ctx) return;

  ctx.clearRect(0, 0, canvas.width, canvas.height);
  const w = canvas.width;
  const h = canvas.height;

  if (studioPoints.length === 0) return;

  const isDragging = (studioDragIdx !== null);

  // 1. Shaded Danger Corridor (Lighter when dragging so user clearly sees details)
  ctx.beginPath();
  studioPoints.forEach((pt, i) => {
    const px = pt.x * w;
    const py = pt.y * h;
    if (i === 0) ctx.moveTo(px, py);
    else ctx.lineTo(px, py);
  });
  ctx.closePath();
  ctx.fillStyle = isDragging ? 'rgba(239, 68, 68, 0.08)' : 'rgba(239, 68, 68, 0.22)';
  ctx.fill();

  // 2. Dashed Amber Perimeter
  ctx.setLineDash([8, 4]);
  ctx.strokeStyle = '#fbbf24';
  ctx.lineWidth = isDragging ? 1.5 : 2;
  ctx.stroke();

  // 3. Control Pin Handles (Minimal, Zero-Occlusion)
  ctx.setLineDash([]);

  studioPoints.forEach((pt, i) => {
    const px = pt.x * w;
    const py = pt.y * h;
    const isThisPointDragged = (studioDragIdx === i);

    // Glowing outer ring (compact 7px, or 9px if currently dragged)
    ctx.beginPath();
    ctx.arc(px, py, isThisPointDragged ? 9 : 7, 0, Math.PI * 2);
    ctx.fillStyle = isThisPointDragged ? '#3b82f6' : '#ef4444';
    ctx.fill();
    ctx.lineWidth = 1.5;
    ctx.strokeStyle = '#ffffff';
    ctx.stroke();

    // Center pinpoint
    ctx.beginPath();
    ctx.arc(px, py, 2, 0, Math.PI * 2);
    ctx.fillStyle = '#ffffff';
    ctx.fill();

    // Crosshair precision guides when dragging (NO text blocks the target image!)
    if (isThisPointDragged) {
      ctx.strokeStyle = 'rgba(255, 255, 255, 0.9)';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(px - 16, py); ctx.lineTo(px - 4, py);
      ctx.moveTo(px + 4, py); ctx.lineTo(px + 16, py);
      ctx.moveTo(px, py - 16); ctx.lineTo(px, py - 4);
      ctx.moveTo(px, py + 4); ctx.lineTo(px, py + 16);
      ctx.stroke();
    }

    // Number tag: ONLY draw when NOT dragging and studioShowLabels is true.
    // When dragging: HIDE ALL text boxes so the underlying image is 100% visible!
    if (!isDragging && studioShowLabels) {
      ctx.font = 'bold 9px "JetBrains Mono", monospace';
      const label = `P${i + 1}`;
      const tw = ctx.measureText(label).width;

      // Smart offset away from center so it never covers the interior of the polygon
      const offsetX = (pt.x > 0.5) ? 10 : -10 - tw - 4;
      const offsetY = (pt.y > 0.5) ? 10 : -10;
      const tagX = Math.min(w - tw - 6, Math.max(4, px + offsetX));
      const tagY = Math.min(h - 4, Math.max(14, py + offsetY));

      ctx.fillStyle = 'rgba(15, 23, 42, 0.8)';
      ctx.fillRect(tagX - 3, tagY - 9, tw + 6, 12);
      ctx.strokeStyle = 'rgba(251, 191, 36, 0.5)';
      ctx.lineWidth = 1;
      ctx.strokeRect(tagX - 3, tagY - 9, tw + 6, 12);
      ctx.fillStyle = '#ffffff';
      ctx.fillText(label, tagX, tagY);
    }
  });

  // Live coordinates in bottom bar
  updateStudioCoordsBar();
}

function applyStudioPreset(type) {
  if (type === 'road_trapezoid') {
    studioPoints = [
      { x: 0.324, y: 0.571, label: 'P1: Top-Left' },
      { x: 0.749, y: 0.619, label: 'P2: Top-Right' },
      { x: 0.702, y: 0.857, label: 'P3: Bottom-Right' },
      { x: 0.064, y: 0.732, label: 'P4: Bottom-Left' }
    ];
  } else if (type === 'rail_corridor') {
    studioPoints = [
      { x: 0.35, y: 0.40, label: 'P1: Top-Left' },
      { x: 0.65, y: 0.40, label: 'P2: Top-Right' },
      { x: 0.85, y: 0.95, label: 'P3: Bottom-Right' },
      { x: 0.15, y: 0.95, label: 'P4: Bottom-Left' }
    ];
  } else if (type === 'wide_crossing') {
    studioPoints = [
      { x: 0.12, y: 0.48, label: 'P1: Top-Left' },
      { x: 0.88, y: 0.52, label: 'P2: Top-Right' },
      { x: 0.95, y: 0.92, label: 'P3: Bottom-Right' },
      { x: 0.05, y: 0.88, label: 'P4: Bottom-Left' }
    ];
  } else if (type === 'reset_default') {
    studioPoints = [
      { x: 0.16, y: 0.54, label: 'P1: Top-Left' },
      { x: 0.82, y: 0.64, label: 'P2: Top-Right' },
      { x: 0.92, y: 0.89, label: 'P3: Bottom-Right' },
      { x: 0.06, y: 0.85, label: 'P4: Bottom-Left' }
    ];
  }
  drawStudioCanvas();
}

// =====================================================================
// TEST ON SIMILAR PHOTOS SUITE
// =====================================================================

function getSelectedGateSimulation() {
  const radios = document.getElementsByName('studioGateOverride');
  for (const r of radios) {
    if (r.checked) return r.value;
  }
  return 'closed';
}

async function runPresetSampleTest(sampleId) {
  const placeholder = document.getElementById('studioTestPlaceholder');
  const outputCard = document.getElementById('studioTestOutputCard');
  if (placeholder) placeholder.innerHTML = '<div class="ph-icon">⏳</div><h4>Running AI Detection...</h4><p>Evaluating gate, ground footprints & intrusion rules...</p>';

  const poly = studioPoints.map(p => [
    Math.round(p.x * 1000) / 1000,
    Math.round(p.y * 1000) / 1000
  ]);

  const payload = {
    sample_id: sampleId,
    polygon: poly,
    gate_closed_override: getSelectedGateSimulation()
  };

  try {
    const res = await fetch('/api/roi/test_preset_sample', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (data.success) {
      renderStudioTestResult(data);
    } else {
      alert(data.error || 'Failed to run test on sample photo.');
    }
  } catch (err) {
    alert('Test error: ' + err.message);
  }
}

async function handleStudioTestFileUpload(event) {
  const file = event.target.files[0];
  if (!file) return;

  const placeholder = document.getElementById('studioTestPlaceholder');
  if (placeholder) {
    placeholder.innerHTML = `<div class="ph-icon">⏳</div><h4>Testing ${file.name}...</h4><p>Running fine-tuned YOLO & intrusion boundary verification...</p>`;
  }

  const poly = studioPoints.map(p => [
    Math.round(p.x * 1000) / 1000,
    Math.round(p.y * 1000) / 1000
  ]);

  const formData = new FormData();
  formData.append('file', file);
  formData.append('polygon', JSON.stringify(poly));
  formData.append('gate_closed_override', getSelectedGateSimulation());

  try {
    const res = await fetch('/api/roi/test_image', {
      method: 'POST',
      body: formData
    });
    const data = await res.json();
    if (data.success) {
      renderStudioTestResult(data);
      event.target.value = '';
    } else {
      alert(data.error || 'Failed to analyze uploaded photo.');
    }
  } catch (err) {
    alert('Upload test error: ' + err.message);
  }
}

function renderStudioTestResult(data) {
  lastStudioTestResult = data;
  const placeholder = document.getElementById('studioTestPlaceholder');
  const outputCard = document.getElementById('studioTestOutputCard');
  if (placeholder) placeholder.style.display = 'none';
  if (outputCard) outputCard.style.display = 'flex';

  const banner = document.getElementById('studioTestBanner');
  const icon = document.getElementById('studioTestBannerIcon');
  const title = document.getElementById('studioTestBannerTitle');
  const sub = document.getElementById('studioTestBannerSub');

  if (banner && icon && title && sub) {
    banner.className = 'test-banner';
    if (data.emergency_level === 'CRITICAL_TRESPASSER') {
      banner.classList.add('danger');
      icon.textContent = '🚨';
      title.textContent = 'CRITICAL INTRUSION: PERSON ON TRACKS';
      sub.textContent = `${data.trespass_count} student ground-footprint inside crossing corridor with inbound train!`;
    } else if (data.emergency_level === 'WARNING_TRESPASSER') {
      banner.classList.add('caution');
      icon.textContent = '⚠️';
      title.textContent = 'WARNING: PEDESTRIAN IN RESTRICTED ZONE';
      sub.textContent = `${data.trespass_count} person inside danger zone while gate closed.`;
    } else if (data.train_detected) {
      banner.classList.add('caution');
      icon.textContent = '🚂';
      title.textContent = 'INCOMING TRAIN DETECTED';
      sub.textContent = 'Gate closed. Crossing corridor is 100% CLEAR. Train passing safely.';
    } else {
      banner.classList.add('safe');
      icon.textContent = '🟢';
      title.textContent = 'SAFETY VERIFIED: ALL CLEAR';
      sub.textContent = `Corridor secure. ${data.person_count} bystander(s) safely outside danger zone.`;
    }
  }

  const img = document.getElementById('studioTestResultImg');
  if (img) img.src = data.preview_base64;

  const mIntruders = document.getElementById('studioTestIntruders');
  const mPersons = document.getElementById('studioTestPersons');
  const mTrain = document.getElementById('studioTestTrain');
  const mGate = document.getElementById('studioTestGate');

  if (mIntruders) mIntruders.textContent = data.trespass_count;
  if (mPersons) mPersons.textContent = data.person_count;
  if (mTrain) mTrain.textContent = data.train_detected ? `YES (${Math.round(data.train_occupancy_ratio * 100)}%)` : 'NONE';
  if (mGate) mGate.textContent = `${data.gate_state} (${data.boom_angle}°)`;

  const fname = document.getElementById('studioTestResultFilename');
  if (fname && data.download_filename) {
    fname.textContent = `File: ${data.download_filename}`;
  }
}

function downloadStudioTestResult() {
  if (!lastStudioTestResult || !lastStudioTestResult.download_url) {
    alert('No test result available to download.');
    return;
  }
  const a = document.createElement('a');
  a.href = lastStudioTestResult.download_url;
  a.download = lastStudioTestResult.download_filename || 'Amrita_ROI_Test_Proof.jpg';
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
}

// Wire Drag and Drop for Test Pane
const testDropzone = document.getElementById('studioTestDropzone');
if (testDropzone) {
  ['dragenter', 'dragover'].forEach(name => {
    testDropzone.addEventListener(name, (e) => {
      e.preventDefault();
      testDropzone.style.borderColor = '#22d3ee';
      testDropzone.style.background = 'rgba(6, 182, 212, 0.15)';
    });
  });

  ['dragleave', 'drop'].forEach(name => {
    testDropzone.addEventListener(name, (e) => {
      e.preventDefault();
      testDropzone.style.borderColor = 'rgba(6, 182, 212, 0.35)';
      testDropzone.style.background = 'rgba(6, 182, 212, 0.03)';
    });
  });

  testDropzone.addEventListener('drop', (e) => {
    const files = e.dataTransfer.files;
    if (files.length > 0) {
      handleStudioTestFileUpload({ target: { files: files } });
    }
  });
}



