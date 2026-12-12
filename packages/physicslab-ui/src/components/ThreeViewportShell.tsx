import { useEffect, useRef, type ReactNode } from 'react';
import * as THREE from 'three';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
export interface ThreeViewportContext { renderer: THREE.WebGLRenderer; scene: THREE.Scene; camera: THREE.PerspectiveCamera; environment: THREE.Texture }
export interface ThreeViewportShellProps { onReady: (context: ThreeViewportContext) => void | (() => void); className?: string; children?: ReactNode; dprMax?: number }
export function ThreeViewportShell({ onReady, className, children, dprMax = 2 }: ThreeViewportShellProps) {
  const hostRef = useRef<HTMLDivElement>(null), onReadyRef = useRef(onReady); onReadyRef.current = onReady;
  useEffect(() => {
    const host = hostRef.current; if (!host) return;
    let renderer: THREE.WebGLRenderer;
    try { renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false, preserveDrawingBuffer: true, powerPreference: 'high-performance' }); } catch { return; }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, dprMax)); renderer.setSize(host.clientWidth, host.clientHeight); renderer.outputColorSpace = THREE.SRGBColorSpace; renderer.toneMapping = THREE.ACESFilmicToneMapping; host.appendChild(renderer.domElement);
    const scene = new THREE.Scene(); scene.background = new THREE.Color('#10121A');
    const camera = new THREE.PerspectiveCamera(45, Math.max(host.clientWidth, 1) / Math.max(host.clientHeight, 1), 0.01, 1000); camera.position.set(3, 2, 4);
    const pmrem = new THREE.PMREMGenerator(renderer); pmrem.compileCubemapShader();
    const studio = new RoomEnvironment();
    const target = pmrem.fromScene(studio, 0.04), environment = target.texture;
    studio.dispose(); pmrem.dispose(); scene.environment = environment; camera.lookAt(0,0,0);
    const resize = () => { const width = Math.max(host.clientWidth, 1), height = Math.max(host.clientHeight, 1); renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, dprMax)); renderer.setSize(width, height); camera.aspect = width / height; camera.updateProjectionMatrix(); };
    const observer = new ResizeObserver(resize); observer.observe(host);
    renderer.setAnimationLoop(() => renderer.render(scene, camera));
    let disposeHook: void | (() => void);
    const release = () => {
      observer.disconnect(); renderer.setAnimationLoop(null);
      try { disposeHook?.(); } finally { scene.environment = null; target.dispose(); renderer.dispose(); renderer.domElement.remove(); }
    };
    try { disposeHook = onReadyRef.current({ renderer, scene, camera, environment }); }
    catch (error) { release(); throw error; }
    return release;
  }, [dprMax]);
  return <div ref={hostRef} className={className} style={{ position: 'relative', width: '100%', height: '100%', minHeight: 0, overflow: 'hidden' }}>{children}</div>;
}
