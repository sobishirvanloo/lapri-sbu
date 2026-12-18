/* Client-side crop/position/zoom/rotation for participant photo uploads.
   The server still validates and re-encodes every submitted image. */
(() => {
  'use strict';
  const inputs = [...document.querySelectorAll('input[data-image-editor]')];
  if (!inputs.length || !window.File || !window.DataTransfer) return;
  const dialog = document.createElement('dialog');
  dialog.className = 'photo-editor';
  dialog.setAttribute('aria-label', 'ویرایش تصویر');
  dialog.innerHTML = `
    <div class="photo-editor-body" dir="rtl">
      <h2>ویرایش تصویر پیش از آپلود</h2>
      <p>عکس را بکشید یا با دکمه‌ها جابه‌جا کنید؛ اندازه، چرخش و کادر برش را تنظیم کنید.</p>
      <div class="photo-editor-frame"><canvas aria-label="پیش‌نمایش بخش برش‌خورده"></canvas></div>
      <div class="photo-editor-controls">
        <label class="photo-editor-ratio-label">نسبت برش
          <select aria-label="نسبت برش"><option value="original">ابعاد اصلی</option><option value="1:1">مربعی</option><option value="4:3">۴ به ۳</option><option value="16:9">۱۶ به ۹</option></select>
        </label>
        <label class="photo-editor-zoom-label">اندازه تصویر
          <input aria-label="اندازه تصویر" type="range" min="1" max="3" step="0.05" value="1">
        </label>
        <div class="photo-editor-actions">
          <button type="button" data-edit="move-left" aria-label="جابجایی به چپ">چپ ←</button>
          <button type="button" data-edit="move-right" aria-label="جابجایی به راست">راست →</button>
          <button type="button" data-edit="rotate-left" aria-label="چرخش به چپ">چرخش چپ ↶</button>
          <button type="button" data-edit="rotate-right" aria-label="چرخش به راست">چرخش راست ↷</button>
        </div>
      </div>
      <p class="photo-editor-error" role="alert" hidden></p>
      <div class="photo-editor-footer">
        <button type="button" data-edit="cancel">لغو ویرایش</button>
        <button type="button" data-edit="apply">تأیید برش</button>
      </div>
    </div>`;
  document.body.append(dialog);
  const canvas = dialog.querySelector('canvas');
  const ctx = canvas.getContext('2d');
  const ratioInput = dialog.querySelector('select');
  const zoomInput = dialog.querySelector('input[type=range]');
  const error = dialog.querySelector('.photo-editor-error');
  let current = null;
  let image = null;
  let objectUrl = null;
  let turn = 0;
  let dx = 0;
  let dy = 0;
  let pointer = null;
  let processing = false;
  let revision = 0;

  function message(text) { error.textContent = text; error.hidden = !text; }
  function dimensions() { return turn % 2 ? [image.height, image.width] : [image.width, image.height]; }
  function ratio() {
    if (current?.dataset.imageEditor === 'square') return 1;
    if (ratioInput.value === 'original') {
      const [w, h] = dimensions();
      return w / h;
    }
    const [w, h] = ratioInput.value.split(':').map(Number);
    return w / h;
  }
  function resizeCanvas() {
    const aspect = ratio();
    canvas.width = 360;
    canvas.height = Math.max(90, Math.round(360 / aspect));
    dx = dy = 0;
    draw();
  }
  function drawOn(target, width, height) {
    const [iw, ih] = dimensions();
    const scale = Math.max(width / iw, height / ih) * Number(zoomInput.value);
    const dw = iw * scale, dh = ih * scale;
    // Preview-space offsets are scaled to the exported dimensions.
    const x = Math.max((width - dw) / 2, Math.min((dw - width) / 2, dx * width / canvas.width));
    const y = Math.max((height - dh) / 2, Math.min((dh - height) / 2, dy * height / canvas.height));
    target.fillStyle = '#ffffff';
    target.fillRect(0, 0, width, height);
    target.save();
    target.translate(width / 2 + x, height / 2 + y);
    target.rotate(turn * Math.PI / 2);
    target.drawImage(image, -image.width * scale / 2, -image.height * scale / 2, image.width * scale, image.height * scale);
    target.restore();
    return [x * canvas.width / width, y * canvas.height / height];
  }
  function draw() {
    if (!image || !ctx) return;
    [dx, dy] = drawOn(ctx, canvas.width, canvas.height);
  }
  function dispose() {
    revision += 1;
    if (objectUrl) URL.revokeObjectURL(objectUrl);
    objectUrl = null;
    image = null;
    current = null;
    pointer = null;
    processing = false;
    if (dialog.open) dialog.close();
  }
  async function open(input) {
    const file = input.files[0];
    // The source can exceed the server's upload cap; editing may reduce it.
    if (!file || !['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) return;
    dispose();
    const requestId = revision;
    current = input;
    message('');
    turn = dx = dy = 0;
    zoomInput.value = '1';
    ratioInput.value = input.dataset.imageEditor === 'square' ? '1:1' : 'original';
    ratioInput.closest('label').hidden = input.dataset.imageEditor === 'square';
    try {
      objectUrl = URL.createObjectURL(file);
      const loaded = new Image();
      loaded.src = objectUrl;
      await loaded.decode();
      if (revision !== requestId) return;
      image = loaded;
      resizeCanvas();
      dialog.showModal();
    } catch (e) {
      if (revision !== requestId) return;
      message('خواندن تصویر ممکن نیست. لطفاً عکس دیگری انتخاب کنید.');
      dialog.showModal();
    }
  }
  inputs.forEach(input => input.addEventListener('change', () => {
    if (input.dataset.imageEditorApplied === '1') {
      delete input.dataset.imageEditorApplied;
      return;
    }
    void open(input);
  }));
  canvas.addEventListener('pointerdown', event => {
    if (!image) return;
    pointer = { x: event.clientX, y: event.clientY };
    canvas.setPointerCapture(event.pointerId);
  });
  canvas.addEventListener('pointermove', event => {
    if (!pointer) return;
    const rect = canvas.getBoundingClientRect();
    dx += (event.clientX - pointer.x) * canvas.width / rect.width;
    dy += (event.clientY - pointer.y) * canvas.height / rect.height;
    pointer = { x: event.clientX, y: event.clientY };
    draw();
  });
  canvas.addEventListener('pointerup', () => { pointer = null; });
  canvas.addEventListener('pointercancel', () => { pointer = null; });
  ratioInput.addEventListener('change', resizeCanvas);
  zoomInput.addEventListener('input', draw);
  dialog.addEventListener('click', event => {
    const button = event.target.closest('button[data-edit]');
    if (!button) return;
    switch (button.dataset.edit) {
      case 'cancel': dispose(); break;
      case 'move-left': dx -= 24; draw(); break;
      case 'move-right': dx += 24; draw(); break;
      case 'rotate-left': turn = (turn + 3) % 4; resizeCanvas(); break;
      case 'rotate-right': turn = (turn + 1) % 4; resizeCanvas(); break;
      case 'apply': void apply(); break;
    }
  });
  dialog.addEventListener('cancel', () => { dispose(); });
  async function apply() {
    if (!current || !image || processing) return;
    processing = true;
    message('');
    const input = current;
    const requestId = revision;
    const maxBytes = Number(input.dataset.imageMaxBytes);
    const limit = input.dataset.imageEditor === 'square' ? 800 : 1600;
    const aspect = ratio();
    const output = document.createElement('canvas');
    // Bound both axes; extreme portrait photos must not produce huge canvases.
    output.width = Math.max(1, Math.round(Math.min(limit, image.width, limit * aspect)));
    output.height = Math.max(1, Math.round(output.width / aspect));
    const target = output.getContext('2d');
    drawOn(target, output.width, output.height);
    const blob = await new Promise(resolve => output.toBlob(resolve, 'image/jpeg', 0.86));
    if (revision !== requestId) return;
    if (!blob || blob.size > maxBytes) {
      message('خروجی تصویر بیش از حجم مجاز است؛ اندازه را کمتر کنید.');
      processing = false;
      return;
    }
    const transfer = new DataTransfer();
    transfer.items.add(new File([blob], 'edited-photo.jpg', { type: 'image/jpeg' }));
    input.files = transfer.files;
    input.dataset.imageEditorApplied = '1';
    input.setCustomValidity('');
    input.dispatchEvent(new Event('change', { bubbles: true }));
    dispose();
  }
})();
