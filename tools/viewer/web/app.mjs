import { GLB_LIMIT, METADATA_LIMIT, loadModel, parseMetadata, sha256 } from './model.mjs';
import { Viewport, fit, views } from './viewport.mjs';

const $ = selector => document.querySelector(selector);
const state = { ...fit([]), yaw: 0, pitch: 0, preset: 'front', mode: 'neutral', bones: false };
const slots = [];
const fields = new Map();
let contract;
let frame;

function message(element, text = '', error = false) {
  element.textContent = text;
  element.hidden = !text;
  element.classList.toggle('error', error);
}

async function fetchOK(path, options) {
  const response = await fetch(path, options);
  if (!response.ok) {
    const payload = await response.json();
    throw new Error(payload.error ?? `HTTP ${response.status}`);
  }
  return response;
}

function viewName() { return views[state.preset]?.[0] ?? '自由視角'; }

function refreshCamera() {
  for (const button of $('#views').children) button.setAttribute('aria-pressed', button.dataset.view === state.preset);
  $('#camera-readout').textContent = `同步正交 · ${viewName()} · 垂直視野 ${state.height.toFixed(2)} m`;
  if (!frame) frame = requestAnimationFrame(() => {
    frame = undefined;
    for (const slot of slots) slot.viewport.render(state);
  });
}

function resetCamera() {
  Object.assign(state, fit(slots.map(slot => slot.viewport.model)), { preset: 'front', pitch: 0, yaw: 0 });
  refreshCamera();
}

function zoom(factor) { state.height = Math.max(0.12, Math.min(12, state.height * factor)); }

function pan(dx, dy) {
  const yaw = state.yaw * Math.PI / 180;
  const pitch = state.pitch * Math.PI / 180;
  const [x, y, z] = state.target;
  state.target = [
    x - dx * Math.cos(yaw) - dy * Math.sin(yaw) * Math.sin(pitch),
    y + dy * Math.cos(pitch),
    z + dx * Math.sin(yaw) - dy * Math.cos(yaw) * Math.sin(pitch),
  ];
}

function orbit(dx, dy) {
  state.yaw = (state.yaw + dx) % 360;
  state.pitch = Math.max(-85, Math.min(85, state.pitch + dy));
  state.preset = null;
}

function cameraInputs(canvas) {
  let pointer;
  canvas.addEventListener('pointerdown', event => {
    if (event.button !== 0 || pointer !== undefined) return;
    pointer = [event.pointerId, event.clientX, event.clientY];
    canvas.setPointerCapture(event.pointerId);
  });
  canvas.addEventListener('lostpointercapture', () => { pointer = undefined; });
  canvas.addEventListener('pointermove', event => {
    if (pointer?.[0] !== event.pointerId) return;
    const dx = event.clientX - pointer[1], dy = event.clientY - pointer[2];
    pointer = [event.pointerId, event.clientX, event.clientY];
    const units = state.height / canvas.clientHeight;
    if (event.shiftKey) pan(dx * units, dy * units);
    else orbit(-dx * 0.43, dy * 0.43);
    refreshCamera();
  });
  canvas.addEventListener('wheel', event => {
    event.preventDefault();
    zoom(Math.exp(Math.sign(event.deltaY) * 0.095));
    refreshCamera();
  }, { passive: false });
  canvas.addEventListener('keydown', event => {
    const arrows = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };
    if (Object.hasOwn(arrows, event.key)) {
      const [x, y] = arrows[event.key];
      if (event.shiftKey) pan(x * state.height * 0.06, y * state.height * 0.06);
      else orbit(x * 8, -y * 8);
    } else if (event.key === '+' || event.key === '=') zoom(0.88);
    else if (event.key === '-') zoom(1.14);
    else if (event.key === 'Home') resetCamera();
    else return;
    event.preventDefault();
    refreshCamera();
  });
}

function formatCommit(record) {
  const short = record.commit?.slice(0, 12);
  if (!short) return '建置 commit 未提供';
  if (record.local) return `${short}（自填）`;
  return short + (record.core_clean ? '' : '（核心含本機修改）');
}

function reportSlot(slot, model) {
  const { meta, record } = model;
  slot.element.querySelector('.empty').hidden = true;
  const label = slot.element.querySelector('.slot-label');
  label.textContent = label.title = `${record.label} · ${meta.model}`;
  slot.element.querySelector('.height').textContent = `${model.height.toFixed(3)} m`;
  slot.element.querySelector('.facts').textContent = `${model.textured ? '原檔含貼圖' : '原檔無貼圖'} · ${model.bones ? `${model.bones} 骨` : '無骨架'}`;
  const identity = slot.element.querySelector('.identity');
  identity.textContent = `${formatCommit(record)} · 來源 ${meta.source.sha256.slice(0, 12)}`;
  identity.hidden = false;
  slot.element.querySelector('.model-details').hidden = false;
  slot.element.querySelector('.metadata').textContent = JSON.stringify({ record, metadata: meta }, null, 2);
}

async function stored(record) {
  const path = `/models/${record.id}`;
  const [meta, glb] = await Promise.all([
    fetchOK(`${path}/metadata.json`).then(response => response.arrayBuffer()),
    fetchOK(`${path}/character.glb`).then(response => response.arrayBuffer()),
  ]);
  const hashes = await Promise.all([sha256(meta), sha256(glb)]);
  if (hashes[0] !== record.sha256['metadata.json'] || hashes[1] !== record.sha256['character.glb']) {
    throw new Error('GLB 或 metadata SHA-256 與建置紀錄不符');
  }
  return loadModel(glb, parseMetadata(meta), record);
}

async function localFiles(form) {
  const glb = form.elements.glb.files[0], meta = form.elements.metadata.files[0];
  if (!glb || !meta || glb.size > GLB_LIMIT || meta.size > METADATA_LIMIT) {
    throw new Error('請選擇 GLB（最多 64 MiB）及 metadata.json（最多 1 MiB）');
  }
  const [glbBytes, metaBytes] = await Promise.all([glb.arrayBuffer(), meta.arrayBuffer()]);
  const [glbHash, metaHash] = await Promise.all([sha256(glbBytes), sha256(metaBytes)]);
  const commit = form.elements.commit.value.trim().toLowerCase();
  return loadModel(glbBytes, parseMetadata(metaBytes), {
    label: glb.name, commit: commit || null, local: true,
    sha256: { 'character.glb': glbHash, 'metadata.json': metaHash },
  });
}

function updateComparison() {
  const models = slots.map(slot => slot.viewport.model);
  const body = $('#parameter-comparison tbody');
  body.replaceChildren();
  const names = new Set([...fields.keys(), ...models.flatMap(model => Object.keys(model?.meta.parameters ?? {}))]);
  for (const name of names) {
    const values = models.map(model => model?.meta.parameters[name]);
    const row = body.insertRow();
    for (const value of [name, ...values]) row.insertCell().textContent = value ?? '—';
    row.classList.toggle('changed', values.every(value => value !== undefined) && values[0] !== values[1]);
  }
  $('#save-image').disabled = $('#save-review').disabled = !models.every(Boolean);
}

function populate(values) {
  for (const [name, input] of fields) input.value = values[name] ?? input.defaultValue;
}

async function replaceModel(slot, factory, { refit = !slot.viewport.model } = {}) {
  const request = ++slot.request;
  message(slot.status, '載入 GLB…');
  try {
    const model = await factory();
    if (request !== slot.request) {
      model.dispose();
      return false;
    }
    slot.viewport.setModel(model);
    reportSlot(slot, model);
    if (slot.index === 1 && Object.hasOwn(contract.catalog, model.meta.model)) {
      $('#model-id').value = model.meta.model;
      makeFields();
      populate(model.meta.parameters);
    }
    updateComparison();
    if (refit) resetCamera();
    else refreshCamera();
    message(slot.status);
    return true;
  } catch (error) {
    if (request === slot.request) message(slot.status, `載入失敗。${error.message}`, true);
    return false;
  }
}

function createSlot(label, index) {
  const element = $('#stage-template').content.firstElementChild.cloneNode(true);
  element.dataset.slot = index;
  element.querySelector('h3').textContent = label;
  $('#stages').append(element);
  const canvas = element.querySelector('canvas');
  canvas.setAttribute('aria-label', `${label}模型正交視圖`);
  const slot = { index, label, element, viewport: new Viewport(canvas), status: element.querySelector('.slot-status'), request: 0 };
  cameraInputs(canvas);
  new ResizeObserver(refreshCamera).observe(canvas);
  const form = element.querySelector('.import-form');
  form.addEventListener('submit', event => {
    event.preventDefault();
    replaceModel(slot, () => localFiles(form));
  });
  for (const record of contract.presets) {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = `載入${record.label}`;
    button.addEventListener('click', () => replaceModel(slot, () => stored(record)));
    element.querySelector('.preset-buttons').append(button);
  }
  return slot;
}

function makeFields() {
  fields.clear();
  $('#parameter-fields').replaceChildren();
  const model = $('#model-id').value;
  const { schema_document: schema, capabilities } = contract.catalog[model];
  const properties = capabilities.morph ? schema.properties.parameters.properties : {};
  $('.param-head').hidden = $('#reset-parameters').hidden = !capabilities.morph;
  const detail = capabilities.morph ? 'v2 · 組合仍須通過靜止檢查'
    : capabilities.armature ? '固定 T 姿 · ' + capabilities.bones + ' 骨 · ' + capabilities.shape_keys + ' 個形態鍵' : '固定原型 · 無骨架';
  $('#model-description').textContent = `${model} · ${detail}`;
  for (const [name, spec] of Object.entries(properties)) {
    if (spec['x-models'] && !spec['x-models'].includes(model)) continue;
    const label = document.createElement('label');
    label.className = 'parameter';
    const description = document.createElement('span');
    const minmax = document.createElement('small');
    minmax.id = `range-${name}`;
    minmax.textContent = `${spec.minimum} – ${spec.maximum} · ${spec['x-unit'] ?? ''}`;
    const title = document.createElement('strong');
    title.textContent = name;
    description.append(title, minmax);
    const field = document.createElement('input');
    field.setAttribute('aria-label', name);
    field.setAttribute('aria-describedby', minmax.id);
    field.title = spec.description ?? name;
    Object.assign(field, {
      name, type: 'number', step: 'any', min: spec.minimum, max: spec.maximum,
      defaultValue: spec.default, required: true,
    });
    label.append(description, field);
    $('#parameter-fields').append(label);
    fields.set(name, field);
  }
}

function configFromForm() {
  if (!$('#parameter-form').reportValidity()) return null;
  return {
    model: $('#model-id').value,
    parameters: Object.fromEntries([...fields].map(([name, input]) => [name, input.valueAsNumber])),
  };
}

function download(blob, name) {
  const url = URL.createObjectURL(blob);
  const link = Object.assign(document.createElement('a'), { href: url, download: name });
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

function downloadJSON(value, name) {
  download(new Blob([JSON.stringify(value, null, 2) + '\n'], { type: 'application/json' }), name);
}

function capture() {
  const cell = { width: 560, height: 690 };
  const canvas = Object.assign(document.createElement('canvas'), { width: cell.width * 2, height: cell.height + 124 });
  const context = canvas.getContext('2d');
  context.fillStyle = '#f5f5ef';
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.fillStyle = '#1f302d';
  context.font = '600 23px system-ui, sans-serif';
  context.fillText('AgentMesh · 模型比較', 18, 30);
  context.font = '15px system-ui, sans-serif';
  const mode = $('#mode').selectedOptions[0].textContent;
  context.fillText(`${viewName()}   /   垂直視野 ${state.height.toFixed(3)} m   /   ${mode}${state.bones ? ' + 骨架' : ''}`, 18, 56);
  for (const slot of slots) {
    const x = slot.index * cell.width;
    slot.viewport.render(state, { ...cell, context, x, y: 68 });
    const model = slot.viewport.model;
    context.fillText(`${slot.label} · ${model.record.label} · ${model.height.toFixed(3)} m`, x + 18, canvas.height - 33, cell.width - 36);
    context.fillText(`${formatCommit(model.record)} · 來源 ${model.meta.source.sha256.slice(0, 12)}`, x + 18, canvas.height - 12, cell.width - 36);
  }
  refreshCamera();
  canvas.toBlob(blob => { if (blob) download(blob, 'agentmesh-comparison.png'); }, 'image/png');
}

function review() {
  downloadJSON({
    reviewed_at: new Date().toISOString(), notes: $('#notes').value,
    camera: state,
    models: slots.map(({ label, viewport: { model } }) => ({
      role: label, build: model.record, model: model.meta.model,
      source: model.meta.source, parameters: model.meta.parameters,
      height_m: model.height, textured: model.textured, bones: model.bones,
    })),
  }, 'agentmesh-review.json');
}

async function rebuild(event) {
  event.preventDefault();
  const config = configFromForm();
  if (!config) return;
  const status = $('#build-status');
  const slot = slots[1];
  const request = slot.request;
  $('#parameters').disabled = true;
  message(status, 'Blender 正在重建候選模型…');
  try {
    const response = await fetchOK('/api/build', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(config),
    });
    const record = await response.json();
    const loaded = request === slot.request && await replaceModel(slot, () => stored(record), { refit: slot.viewport.model?.meta.model !== config.model });
    message(status, loaded ? `已載入重建候選。產物位於 runs/${record.id}。` : `已完成重建。產物位於 runs/${record.id}。`);
  } catch (error) {
    message(status, `重建失敗。${error.message}`, true);
  } finally {
    $('#parameters').disabled = false;
  }
}

async function initialize() {
  contract = await fetchOK('/api/contract').then(response => response.json());
  slots.push(createSlot('基準', 0), createSlot('候選', 1));
  const selector = $('#model-id');
  for (const [id, spec] of Object.entries(contract.catalog)) {
    selector.add(new Option(spec.title, id));
  }
  selector.value = contract.schema.properties.model.const;
  selector.addEventListener('change', () => {
    makeFields();
    updateComparison();
    message($('#build-status'), '已切換原型。重建後更新右側模型。');
  });
  makeFields();
  $('#parameters').disabled = false;
  for (const [name, [label, yaw]] of Object.entries(views)) {
    const button = Object.assign(document.createElement('button'), { textContent: label, type: 'button' });
    button.dataset.view = name;
    button.addEventListener('click', () => {
      Object.assign(state, { preset: name, yaw, pitch: 0 });
      refreshCamera();
    });
    $('#views').append(button);
  }
  $('#reset-camera').addEventListener('click', resetCamera);
  $('#mode').addEventListener('change', event => { state.mode = event.target.value; refreshCamera(); });
  $('#bones').addEventListener('change', event => { state.bones = event.target.checked; refreshCamera(); });
  $('#parameter-form').addEventListener('submit', rebuild);
  $('#reset-parameters').addEventListener('click', () => {
    populate({});
    message($('#build-status'), '已恢復表單預設值。重建後即可比較。');
  });
  $('#save-config').addEventListener('click', () => {
    const config = configFromForm();
    if (config) downloadJSON(config, 'agentmesh-candidate.json');
  });
  $('#save-image').addEventListener('click', capture);
  $('#save-review').addEventListener('click', review);
  resetCamera();
  updateComparison();
  const loaded = contract.presets.slice(0, slots.length).map((record, index) => replaceModel(slots[index], () => stored(record)));
  if (!loaded.length) message($('#app-status'), '可開啟本機匯出的 GLB 和 metadata.json，或執行 python -m tools.viewer.server prepare 建立範例。');
  await Promise.all(loaded);
}

initialize().catch(error => message($('#app-status'), `檢視器無法啟動。${error.message}`, true));
