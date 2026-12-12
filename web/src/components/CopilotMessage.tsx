import {Component,memo,type ReactNode} from 'react';
import {KaTeXFormula} from '@physicslab/ui';

class Formula extends Component<{tex:string;display?:boolean}> {
  state={failed:false};
  static getDerivedStateFromError(){return {failed:true};}
  render(){
    const {tex,display}=this.props;
    return this.state.failed?<code>{tex}</code>:<KaTeXFormula formula={tex} displayMode={!!display}/>;
  }
}

function inline(text:string):ReactNode[]{
  return text.split(/(`[^`]+`|\*\*.+?\*\*|\$[^$]+\$)/g).map((s,i)=>{
    if(i%2===0)return s;
    if(s.startsWith('`'))return <code key={i}>{s.slice(1,-1)}</code>;
    if(s.startsWith('*'))return <strong key={i}>{inline(s.slice(2,-2))}</strong>;
    return <Formula key={i+s} tex={s.slice(1,-1)}/>;
  });
}
const cells=(line:string)=>line.trim().slice(1,-1).split('|').map(s=>s.trim());
function markdown(text:string){
  const lines=text.split('\n').map(s=>s.trim()),nodes:ReactNode[]=[];
  for(let i=0;i<lines.length;){
    const key=i,line=lines[i++];
    if(!line)continue;
    const heading=line.match(/^(#{1,3})\s+(.+)/);
    if(heading){
      const Tag=heading[1].length===1?'h1':heading[1].length===2?'h2':'h3';
      nodes.push(<Tag key={key}>{inline(heading[2])}</Tag>);
    }else if(/^\|.*\|$/.test(line)&&/^\|(\s*:?-{3,}:?\s*\|)+$/.test(lines[i])){
      i++;
      const rows=[];
      while(/^\|.*\|$/.test(lines[i]))rows.push(cells(lines[i++]));
      nodes.push(<div key={key} className="as-table-wrap"><table className="as-table">
        <thead><tr>{cells(line).map((s,j)=><th key={j}>{inline(s)}</th>)}</tr></thead>
        <tbody>{rows.map((row,r)=><tr key={r}>{row.map((s,j)=><td key={j}>{inline(s)}</td>)}</tr>)}</tbody>
      </table></div>);
    }else if(/^(?:[-*]|\d+\.)\s+/.test(line)){
      const List=/^\d/.test(line)?'ol':'ul',marker=List==='ol'?/^\d+\.\s+/:/^[-*]\s+/;
      const items=[line];
      while(marker.test(lines[i]))items.push(lines[i++]);
      nodes.push(<List key={key}>{items.map((s,j)=><li key={j}>{inline(s.replace(marker,''))}</li>)}</List>);
    }else nodes.push(<p key={key}>{inline(line)}</p>);
  }
  return nodes;
}
export const CopilotMessage=memo(function CopilotMessage({content}:{content:string}){
  const parts=content.replace(/\r\n/g,'\n').split(/(```[\s\S]*?(?:```|$)|\$\$[\s\S]*?(?:\$\$|$))/g);
  return <div className="cp-md">{parts.map((part,i)=>{
    if(i%2===0)return markdown(part);
    if(part.startsWith('```'))return <pre key={i}><code>{part.slice(3).replace(/```$/,'').replace(/^[\w+-]*\n/,'')}</code></pre>;
    if(part.length<4||!part.endsWith('$$'))return part;
    return <div className="cp-math" key={i}><Formula key={part} tex={part.slice(2,-2).trim()} display/></div>;
  })}</div>;
});
