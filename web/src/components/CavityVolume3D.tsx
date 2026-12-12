import * as T from 'three';
import type {Frame} from '../api/types';
import {InstrumentViewport} from './InstrumentViewport';

function build(group:T.Group){
  const box=new T.BoxGeometry(),wall=new T.Mesh(box,new T.MeshStandardMaterial({color:0xc3cbd6,metalness:.85,roughness:.24,transparent:true,opacity:.09,depthWrite:false,side:T.BackSide}));
  const edges=new T.LineSegments(new T.EdgesGeometry(box),new T.LineBasicMaterial({color:0xb9c5d9}));
  const material=new T.MeshBasicMaterial({side:T.DoubleSide,transparent:true,opacity:.89,toneMapped:false});
  const slice=new T.Mesh(new T.PlaneGeometry(),material);group.add(wall,edges,slice);
  let texture:T.DataTexture|undefined;
  return {update(frame:Frame){
    const p=frame.header.params, panel=frame.header.panels.find(v=>v.palette==='signed')??frame.header.panels[0];
    const dims=[p.Lx,p.Ly,p.Lz],scale=3.8/Math.max(...dims);wall.scale.fromArray(dims).multiplyScalar(scale);edges.scale.copy(wall.scale);
    const [i,j,k]=[[0,1,2],[0,2,1],[1,2,0]][p.plane];
    const axes=[new T.Vector3(1,0,0),new T.Vector3(0,1,0),new T.Vector3(0,0,1)];
    slice.quaternion.setFromRotationMatrix(new T.Matrix4().makeBasis(axes[i],axes[j],axes[i].clone().cross(axes[j])));
    slice.scale.set(dims[i]*scale,dims[j]*scale,1);slice.position.copy(axes[k]).multiplyScalar((p.slice/100-.5)*dims[k]*scale);
    const field=panel&&frame.floats[panel.blob];slice.visible=!!field;if(!field)return;
    const [rows,cols]=panel.shape;
    if(!texture||texture.image.width!==cols||texture.image.height!==rows){texture?.dispose();texture=new T.DataTexture(new Uint8Array(rows*cols*4),cols,rows);texture.magFilter=T.LinearFilter;texture.minFilter=T.LinearFilter;texture.colorSpace=T.SRGBColorSpace;material.map=texture;material.needsUpdate=true;}
    const rgb=texture.image.data;
    for(let n=0;n<field.length;n++){const v=Math.min(1,Math.abs(field[n])),pos=field[n]>=0,o=4*n;
      rgb[o]=32+v*(pos?218:35);rgb[o+1]=38+v*(pos?62:128);rgb[o+2]=53+v*(pos?49:202);rgb[o+3]=160+95*v;}
    texture.needsUpdate=true;
  },dispose(){texture?.dispose();}};
}
export function CavityVolume3D({frame}:{frame:Frame}){return <InstrumentViewport data={frame} build={build}/>;}
