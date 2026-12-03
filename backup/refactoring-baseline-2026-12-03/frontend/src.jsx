import React,{useState,useEffect,useRef} from 'react';
import {createRoot} from 'react-dom/client';

// B12: API 주소를 한 곳에서 설정. 기본값은 기존 주소와 같다.
const API_BASE = import.meta.env.VITE_API_BASE ?? 'http://localhost:8000';
const TITLE_MAX = 200;

class ApiError extends Error {
 constructor(status, message){super(message);this.status=status;}
}

// B07: detail은 문자열(HTTPException) 또는 검증 오류 배열(Pydantic)이다 (D3).
function errorMessage(detail, status){
 if(typeof detail==='string') return detail;
 if(Array.isArray(detail)){const msg=detail.map(d=>d?.msg).filter(Boolean).join(', ');if(msg) return msg;}
 return `요청이 실패했습니다 (${status})`;
}

// B07: 응답 상태를 확인하고, 실패하면 ApiError를 던진다.
async function request(path, {method='GET', json}={}){
 let res;
 try{
  res=await fetch(API_BASE+path,json===undefined?{method}:{method,headers:{'Content-Type':'application/json'},body:JSON.stringify(json)});
 }catch{
  throw new ApiError(0,'서버에 연결할 수 없습니다');
 }
 const data=await res.json().catch(()=>null);
 if(!res.ok) throw new ApiError(res.status,errorMessage(data?.detail,res.status));
 return data;
}

function App(){
 const [items,setItems]=useState([]),[title,setTitle]=useState('');
 const [error,setError]=useState(''),[loading,setLoading]=useState(true);
 const [submitting,setSubmitting]=useState(false),[pendingIds,setPendingIds]=useState(()=>new Set());
 const loadSeq=useRef(0),submittingRef=useRef(false);

 function setPending(id,on){setPendingIds(prev=>{const next=new Set(prev);on?next.add(id):next.delete(id);return next;});}

 async function load(){
  const seq=++loadSeq.current; // B11: 가장 최근 조회의 응답만 반영
  try{
   const data=await request('/api/todos');
   if(seq!==loadSeq.current) return;
   if(!Array.isArray(data)) throw new ApiError(0,'목록을 불러오지 못했습니다');
   setItems(data);
  }catch(e){
   if(seq===loadSeq.current) setError(e.message);
  }finally{
   if(seq===loadSeq.current) setLoading(false);
  }
 }
 useEffect(()=>{load()},[]);

 async function add(e){
  e.preventDefault();
  if(!title.trim()||submittingRef.current) return; // B01, B11: 빈 제목·중복 제출 방지
  submittingRef.current=true;setSubmitting(true);
  try{
   await request('/api/todos',{method:'POST',json:{title}});
   setTitle('');setError(''); // B07: 성공했을 때만 입력값을 비운다
   await load();
  }catch(err){
   setError(err.message);
  }finally{
   submittingRef.current=false;setSubmitting(false);
  }
 }

 async function toggle(t){
  if(pendingIds.has(t.id)) return;
  setPending(t.id,true);
  try{
   const row=await request('/api/todos/'+t.id,{method:'PATCH',json:{completed:!t.completed}});
   setItems(prev=>prev.map(i=>i.id===row.id?row:i)); // B03: 서버가 돌려준 행으로 화면 갱신
   setError('');
  }catch(err){
   if(err.status===404){setItems(prev=>prev.filter(i=>i.id!==t.id));setError('이미 삭제된 항목입니다');}
   else setError(err.message);
  }finally{
   setPending(t.id,false);
  }
 }

 async function remove(t){
  if(pendingIds.has(t.id)) return;
  setPending(t.id,true);
  try{
   await request('/api/todos/'+t.id,{method:'DELETE'});
   setError('');
  }catch(err){
   setError(err.status===404?'이미 삭제된 항목입니다':err.message);
  }finally{
   setPending(t.id,false);
  }
  await load();
 }

 return <main><h1>Legacy ToDo</h1>
  {error&&<p role="alert">{error}</p>}
  <form onSubmit={add}><input value={title} maxLength={TITLE_MAX} onChange={e=>setTitle(e.target.value)}/><button disabled={!title.trim()||submitting}>추가</button></form>
  {loading&&<p>불러오는 중…</p>}
  {items.map(t=><div key={t.id}><input type="checkbox" checked={t.completed} disabled={pendingIds.has(t.id)} onChange={()=>toggle(t)}/>{t.title}<button disabled={pendingIds.has(t.id)} onClick={()=>remove(t)}>삭제</button></div>)}
 </main>;
}
createRoot(document.getElementById('root')).render(<App/>);
