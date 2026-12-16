import {
  AmbientLight, Box3, Color, DirectionalLight, GridHelper, OrthographicCamera,
  Scene, Vector3, WebGLRenderer,
} from './vendor/three.bundle.mjs';

export const views = {
  front: ['正面', 0], back: ['背面', 180], left: ['左側', 90], right: ['右側', -90],
  frontLeft: ['前左 45°', 45], frontRight: ['前右 45°', -45],
  backLeft: ['後左 45°', 135], backRight: ['後右 45°', -135],
};

export function fit(models) {
  const bounds = new Box3();
  for (const model of models) if (model) bounds.union(model.bounds);
  return bounds.isEmpty() ? { target: [0, 0.85, 0], height: 2.05 } : {
    target: bounds.getCenter(new Vector3()).toArray(),
    height: bounds.getSize(new Vector3()).y * 1.2,
  };
}

export class Viewport {
  constructor(canvas) {
    this.canvas = canvas;
    this.renderer = new WebGLRenderer({ canvas, antialias: true });
    this.renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    this.scene = new Scene();
    this.scene.background = new Color(0xe5e9e7);
    const key = new DirectionalLight(0xfff5e9, 2.3);
    key.position.set(-3, 5, 5);
    const fill = new DirectionalLight(0xe0edfa, 1.3);
    fill.position.set(3, 4, -4);
    const grid = new GridHelper(4, 16, 0x8ba29a, 0xc4cfca);
    this.scene.add(key, fill, new AmbientLight(0xffffff, 1.15), grid);
    this.camera = new OrthographicCamera();
  }

  setModel(model) {
    if (this.model) {
      this.scene.remove(this.model.root, this.model.skeleton);
      this.model.dispose();
    }
    this.model = model;
    this.scene.add(model.root, model.skeleton);
  }

  render(state, capture = null) {
    const { canvas, camera, renderer } = this;
    const width = Math.max(1, capture?.width ?? canvas.clientWidth);
    const height = Math.max(1, capture?.height ?? canvas.clientHeight);
    const halfY = state.height / 2;
    const halfX = halfY * width / height;
    const target = new Vector3(...state.target);
    const yaw = state.yaw * Math.PI / 180;
    const pitch = state.pitch * Math.PI / 180;
    const offset = new Vector3(Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), Math.cos(yaw) * Math.cos(pitch));
    const distance = Math.max(8, state.height * 2);
    camera.position.copy(target).addScaledVector(offset, distance);
    camera.lookAt(target);
    Object.assign(camera, { left: -halfX, right: halfX, top: halfY, bottom: -halfY, near: 0.01, far: distance * 2 });
    camera.updateProjectionMatrix();
    renderer.setSize(width, height, false);
    this.model?.present(state.mode, state.bones);
    renderer.render(this.scene, camera);
    if (capture) capture.context.drawImage(canvas, capture.x, capture.y, width, height);
  }
}
