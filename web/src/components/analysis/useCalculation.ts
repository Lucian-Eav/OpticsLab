import {useEffect,useState} from 'react';

/** A result belongs to one input, even when requests finish out of order. */
export function useCalculation<T>(run:(()=>Promise<T>)|undefined, delay=160){
  const [state,setState]=useState<{run:typeof run;data?:T;error?:string}>();
  useEffect(()=>{
    if(!run)return;
    let live=true;
    const timer=setTimeout(()=>run().then(data=>{if(live)setState({run,data})},e=>{if(live)setState({run,error:String(e)})}),delay);
    return ()=>{live=false;clearTimeout(timer)};
  },[run,delay]);
  return state?.run===run?state:undefined;
}
