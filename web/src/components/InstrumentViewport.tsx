import {useLayoutEffect,useRef,type ReactNode} from 'react';
import {ThreeViewportShell,type ThreeViewportContext} from '@physicslab/ui';
import * as T from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';

export interface Instrument<TData> {update:(data:TData)=>void; dispose?:()=>void}
interface Props<D> {data:D; build:(group:T.Group)=>Instrument<D>; children?:ReactNode}
export function InstrumentViewport<D>({data,build,children}:Props<D>){
  const instrument=useRef<Instrument<D>|null>(null),latest=useRef(data);
  useLayoutEffect(()=>{latest.current=data;instrument.current?.update(data);},[data]);
  function ready({scene,camera,renderer}:ThreeViewportContext){
    camera.up.set(0,0,1);camera.position.set(4.2,-5.8,4);camera.lookAt(0,0,0);
    const controls=new OrbitControls(camera,renderer.domElement);controls.enableDamping=true;controls.minDistance=.8;controls.maxDistance=25;controls.saveState();
    const reset=()=>controls.reset();renderer.domElement.addEventListener('dblclick',reset);
    const group=new T.Group();scene.add(group,new T.HemisphereLight(0xffffff,0x71749a,1.6));
    const model=build(group);instrument.current=model;model.update(latest.current);
    renderer.setAnimationLoop(()=>{controls.update();renderer.render(scene,camera);});
    return ()=>{instrument.current=null;controls.dispose();renderer.domElement.removeEventListener('dblclick',reset);model.dispose?.();
      group.traverse(obj=>{if(obj instanceof T.Mesh||obj instanceof T.Line){obj.geometry.dispose();for(const mat of [obj.material].flat())mat.dispose();}});};
  }
  return <ThreeViewportShell onReady={ready}>{children}</ThreeViewportShell>;
}
