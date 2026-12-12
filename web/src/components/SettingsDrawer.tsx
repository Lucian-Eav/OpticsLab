import {useEffect} from 'react';
import type {RenderQuality,ThemeMode} from '../utils/storage';
interface Props {theme:ThemeMode;quality:RenderQuality;bloom:boolean;onBloom:(v:boolean)=>void;onTheme:(v:ThemeMode)=>void;onQuality:(v:RenderQuality)=>void;onClose:()=>void;onAssistant:()=>void;onProjects:()=>void}
export function SettingsDrawer({theme,quality,bloom,onBloom,onTheme,onQuality,onClose,onAssistant,onProjects}:Props){
  useEffect(()=>{const key=(e:KeyboardEvent)=>{if(e.key==='Escape')onClose();};window.addEventListener('keydown',key);return()=>window.removeEventListener('keydown',key);},[onClose]);
  return <><button className="st-backdrop" aria-label="关闭设置" onClick={onClose}/><aside className="st-drawer pl-fade-in" role="dialog" aria-modal="true" aria-label="设置与工具"><header><h2>设置与工具</h2><button aria-label="关闭" onClick={onClose}>×</button></header>
    <section><h3>外观与主题</h3><div className="st-segment"><button aria-pressed={theme==='dark'} onClick={()=>onTheme('dark')}>深色实验室</button><button aria-pressed={theme==='light'} onClick={()=>onTheme('light')}>浅色科研报告</button></div><small>浅色模式优化图表与报告的阅读对比度。</small></section>
    <section><h3>三维渲染品质</h3><div className="st-segment"><button aria-pressed={quality==='standard'} onClick={()=>onQuality('standard')}>标准（流畅）</button><button aria-pressed={quality==='high'} onClick={()=>onQuality('high')}>高画质（精细）</button></div></section>
    <section><h3>激光柔和辉光 (Subtle Glow)</h3><div className="st-segment">
      <button aria-pressed={bloom} onClick={()=>onBloom(true)}>开启（柔和激光辉光）</button>
      <button aria-pressed={!bloom} onClick={()=>onBloom(false)}>关闭（锐利工程光束）</button>
    </div></section>
    <section><h3>快捷入口</h3><button onClick={onAssistant}>配置 AI 光学副驾驶</button><button onClick={onProjects}>项目与实验管理</button></section>
    <section><h3>全局快捷键</h3><dl className="st-keys">{[['Ctrl+K','快速查找实验'],['Esc','关闭侧栏与弹窗'],['左键拖拽','旋转三维台'],['滚轮','缩放'],['Enter','副驾驶提问']].map(([k,v])=><div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl></section>
    <section><h3>版本与运行信息</h3><p>OpticsLab · 99 精选光学实验 · 3 套自由台 · 5 模块定量分析 · Tauri 2 + React + Three.js + Python 求解内核</p></section>
  </aside></>;
}
