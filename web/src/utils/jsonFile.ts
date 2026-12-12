export function downloadJsonFile(filename:string,text:string){
  const url=URL.createObjectURL(new Blob([text],{type:'application/json;charset=utf-8'}));
  const link=document.createElement('a');link.href=url;link.download=filename;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
export function readUploadedText(file:File){if(file.size>1024*1024)throw Error('光路文件过大');return file.text();}
