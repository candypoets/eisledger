// In-process lab coordination, not a durable execution registry.
export function mutexes() {
 const tails=new Map();
 return async function locked(key,run) {
  const previous=tails.get(key)??Promise.resolve();let release;
  const current=new Promise(resolve=>{release=resolve;});tails.set(key,current);
  await previous;
  try{return await run();}finally{release();if(tails.get(key)===current)tails.delete(key);}
 };
}

export async function transactionPool(items,limit,run,{onError=()=>{},onActivity=()=>{}}={}) {
 if(!Number.isInteger(limit)||limit<1||limit>32)throw Error('Transaction concurrency must be 1..32');
 let next=0,active=0,failed=false,failure;const outcomes=new Array(items.length);
 async function worker(){
  while(!failed&&next<items.length){
   const index=next++;active++;onActivity(active);
   try{outcomes[index]=await run(items[index],index);}
   catch(error){if(!failed){failed=true;failure=error;onError(error);}}
   finally{active--;onActivity(active);}
  }
 }
 // Drain admitted transactions before returning, including on failure.
 await Promise.all(Array.from({length:Math.min(limit,items.length)},worker));
 if(failed)throw failure;return outcomes;
}

export function semaphore(limit){
 if(!Number.isInteger(limit)||limit<1)throw Error('Positive concurrency required');
 let active=0;const waiting=[];
 return async function limited(run){
  if(active>=limit)await new Promise(resolve=>waiting.push(resolve));else active++;
  try{return await run();}finally{const next=waiting.shift();if(next)next();else active--;}
 };
}

