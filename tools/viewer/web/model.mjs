import {
  Box3, BufferGeometry, DoubleSide, Float32BufferAttribute, GLTFLoader, LineBasicMaterial,
  LineSegments, LoadingManager, MeshBasicMaterial, MeshStandardMaterial, Vector3,
} from './vendor/three.bundle.mjs';

export const GLB_LIMIT = 64 * 1024 * 1024;
export const METADATA_LIMIT = 1024 * 1024;
const digestPattern = /^[a-f0-9]{64}$/i;

export async function sha256(buffer) {
  const digest = await crypto.subtle.digest('SHA-256', buffer);
  return Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, '0')).join('');
}

export function glbDocument(bytes) {
  if (bytes.byteLength < 20 || bytes.byteLength > GLB_LIMIT) throw new Error('GLB 檔案大小無效');
  const header = new DataView(bytes);
  const jsonSize = header.getUint32(12, true);
  if (header.getUint32(0, true) !== 0x46546c67 || header.getUint32(4, true) !== 2 ||
      header.getUint32(8, true) !== bytes.byteLength || header.getUint32(16, true) !== 0x4e4f534a ||
      jsonSize % 4 !== 0 || jsonSize > bytes.byteLength - 20) {
    throw new Error('無效的 GLB 2.0 檔頭');
  }
  const doc = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(new Uint8Array(bytes, 20, jsonSize)));
  if (doc?.asset?.version !== '2.0' || !doc.meshes?.length) throw new Error('GLB 沒有可檢視的網格');
  if ([...(doc.buffers ?? []), ...(doc.images ?? [])].some(item => item.uri !== undefined)) {
    throw new Error('請使用緩衝區與貼圖皆內嵌的 GLB');
  }
  if (doc.extensionsRequired?.some(name => /draco|meshopt|basisu/i.test(name))) {
    throw new Error('此 GLB 需要額外的壓縮解碼器');
  }
  return doc;
}

export function parseMetadata(bytes) {
  if (bytes.byteLength > METADATA_LIMIT) throw new Error('metadata.json 超出大小限制');
  const meta = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(bytes));
  if (!meta || typeof meta.model !== 'string' || !meta.source ||
      !digestPattern.test(meta.source.sha256) || !meta.parameters ||
      typeof meta.parameters !== 'object' || Array.isArray(meta.parameters) ||
      Object.values(meta.parameters).some(value => !Number.isFinite(value))) {
    throw new Error('請配對含模型 ID、來源 SHA-256 與數值參數的 AgentMesh metadata.json');
  }
  return meta;
}

function neutral(original) {
  const needsAlpha = original.transparent || original.alphaTest > 0;
  const material = new MeshStandardMaterial({
    color: 0xd9dce0, roughness: 0.86, side: original.side,
    transparent: original.transparent, opacity: original.opacity, alphaTest: original.alphaTest,
    depthWrite: original.depthWrite, map: needsAlpha ? original.map : null,
    alphaMap: original.alphaMap,
  });
  if (material.map) {
    material.onBeforeCompile = shader => {
      shader.fragmentShader = shader.fragmentShader.replace(
        '#include <map_fragment>', 'diffuseColor.a *= texture2D(map, vMapUv).a;',
      );
    };
  }
  return material;
}

function skeletonFor(bones) {
  const positions = [];
  const point = new Vector3();
  for (const bone of bones) {
    if (!bones.has(bone.parent)) continue;
    positions.push(...bone.parent.getWorldPosition(point).toArray(), ...bone.getWorldPosition(point).toArray());
  }
  const geometry = new BufferGeometry();
  geometry.setAttribute('position', new Float32BufferAttribute(positions, 3));
  const result = new LineSegments(geometry, new LineBasicMaterial({
    color: 0x15675a, depthTest: false, depthWrite: false, transparent: true, opacity: 0.95,
  }));
  result.renderOrder = 10;
  return result;
}

export async function loadModel(bytes, meta, record) {
  const doc = glbDocument(bytes);
  const manager = new LoadingManager();
  manager.setURLModifier(url => {
    if (!url.startsWith('blob:')) throw new Error('GLB 僅能存取內嵌資源');
    return url;
  });
  const gltf = await new GLTFLoader(manager).parseAsync(bytes, '');
  const root = gltf.scene;
  root.updateMatrixWorld(true);
  const meshes = [];
  const bones = new Set();
  const geometries = new Set();
  const materials = new Set();
  const textures = new Set();
  root.traverse(object => {
    if (!object.isMesh) return;
    const original = object.material;
    const isArray = Array.isArray(original);
    const originals = isArray ? original : [original];
    const replacements = originals.map(neutral);
    for (const material of [...originals, ...replacements]) {
      materials.add(material);
      for (const value of Object.values(material)) if (value?.isTexture) textures.add(value);
    }
    if (object.isSkinnedMesh) {
      for (const bone of object.skeleton.bones) bones.add(bone);
    }
    geometries.add(object.geometry);
    meshes.push({ object, original, neutral: isArray ? replacements : replacements[0] });
  });
  const bounds = new Box3().setFromObject(root, true);
  const size = bounds.getSize(new Vector3());
  const wire = new MeshBasicMaterial({ color: 0x293f43, wireframe: true, side: DoubleSide });
  const skeleton = skeletonFor(bones);
  const skeletons = new Set(meshes.map(({ object }) => object.skeleton).filter(Boolean));
  const dispose = () => {
    for (const item of [...geometries, ...materials, ...textures, ...skeletons, wire, skeleton.geometry, skeleton.material]) {
      item.dispose();
    }
    for (const image of new Set([...textures].map(texture => texture.image))) image?.close?.();
  };
  if (!meshes.length || ![size.x, size.y, size.z, ...bounds.min.toArray(), ...bounds.max.toArray()].every(Number.isFinite) || size.y <= 0) {
    dispose();
    throw new Error('GLB 沒有有效的靜止幾何範圍');
  }
  return {
    root, bounds, height: size.y, bones: bones.size, textured: Boolean(doc.textures?.length),
    meta, record, skeleton, dispose,
    present(mode, showBones) {
      for (const { object, original, neutral: replacement } of meshes) {
        object.material = mode === 'original' ? original : mode === 'wire' ? wire : replacement;
      }
      skeleton.visible = showBones && bones.size > 0;
    },
  };
}
